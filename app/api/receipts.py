"""Receipt routes: upload and read one receipt, and serve its stored image."""
from __future__ import annotations

import mimetypes
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

import lists
import vision

APP_DIR = Path(__file__).resolve().parent.parent
UPLOADS_DIR = APP_DIR / "uploads"
UPLOADS_DIR.mkdir(exist_ok=True)

_RECEIPT_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

router = APIRouter()


@router.get("/api/categories")
def categories() -> list[str]:
    return lists.CATEGORIES


@router.get("/api/countries")
def countries() -> list[str]:
    return lists.COUNTRIES_OF_BOOKING


@router.get("/api/chargeable-options")
def chargeable_options() -> list[str]:
    return lists.CHARGEABLE_OPTIONS


@router.get("/api/lists")
def dropdown_lists() -> dict:
    """The template's client and project names, validated-by, office currencies and claim descriptions."""
    template = lists.template_lists()
    return {
        "clients": list(template.clients),
        "projects": list(template.projects),
        "validated_by": template.validated_by,
        "office_currency": lists.OFFICE_CURRENCY,
        "descriptions": {c: lists.description_for(c) for c in lists.CATEGORIES},
    }


@router.post("/api/extract")
async def extract(file: UploadFile = File(...)) -> dict:
    if not vision.settings()["api_key"]:
        raise HTTPException(status_code=500, detail=vision.MISSING_KEY_MESSAGE)
    receipt_id = str(uuid.uuid4())
    data = await file.read()
    suffix = Path(file.filename or "receipt.jpg").suffix or ".jpg"
    (UPLOADS_DIR / f"{receipt_id}{suffix}").write_bytes(data)
    media_type = mimetypes.guess_type(f"receipt{suffix}")[0] or "image/jpeg"
    try:
        extracted = vision.extract_receipt_images([(media_type, data)])
    except vision.ExtractionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return {"receipt_id": receipt_id, "image_url": f"/api/receipts/{receipt_id}/image", **extracted.response_fields()}


@router.get("/api/receipts/{receipt_id}/image")
def receipt_image(receipt_id: str) -> FileResponse:
    """The stored receipt image. An id that is no UUID finds nothing."""
    if _RECEIPT_ID.match(receipt_id):
        matches = sorted(UPLOADS_DIR.glob(f"{receipt_id}.*"))
        if matches:
            return FileResponse(matches[0])
    raise HTTPException(status_code=404, detail="No stored image for this receipt; upload it again.")
