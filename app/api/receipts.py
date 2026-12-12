"""Receipt routes: upload and read one receipt, and serve its stored image."""
from __future__ import annotations

import mimetypes
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

import lists
import pdf_pages
import vision

APP_DIR = Path(__file__).resolve().parent.parent
UPLOADS_DIR = APP_DIR / "uploads"
UPLOADS_DIR.mkdir(exist_ok=True)

_RECEIPT_ID = re.compile(r"[A-Za-z0-9-]{1,64}")   # fullmatch only: path and wildcard characters never reach glob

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
    pdf_pages_read = None
    if pdf_pages.is_pdf(data):
        try:
            # On the event loop, never in a thread pool: PDFium is not thread-safe.
            pages = pdf_pages.render_pages(data)
        except pdf_pages.PdfError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        stored = pdf_pages.png_bytes(pdf_pages.stack(pages))
        (UPLOADS_DIR / f"{receipt_id}.png").write_bytes(stored)
        if len(pages) == 1:
            images = [("image/png", stored)]
        else:
            images = [("image/png", pdf_pages.png_bytes(page)) for page in pages]
        pdf_pages_read = len(pages)
    else:
        suffix = Path(file.filename or "receipt.jpg").suffix or ".jpg"
        (UPLOADS_DIR / f"{receipt_id}{suffix}").write_bytes(data)
        media_type = mimetypes.guess_type(f"receipt{suffix}")[0] or "image/jpeg"
        images = [(media_type, data)]
    try:
        extracted = vision.extract_receipt_images(images)
    except vision.ExtractionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return {"receipt_id": receipt_id, "image_url": f"/api/receipts/{receipt_id}/image", **extracted.response_fields(),
            "rendered_from_pdf": pdf_pages_read is not None, "pdf_pages_read": pdf_pages_read}


def find_stored_image(receipt_id: str) -> Path | None:
    """The first stored upload, in sorted order, named <receipt_id>.*; None for an id outside the rule."""
    if not _RECEIPT_ID.fullmatch(receipt_id):
        return None
    return next(iter(sorted(UPLOADS_DIR.glob(f"{receipt_id}.*"))), None)


@router.get("/api/receipts/{receipt_id}/image")
def receipt_image(receipt_id: str) -> FileResponse:
    """The stored receipt image."""
    path = find_stored_image(receipt_id)
    if path is None:
        raise HTTPException(status_code=404, detail="No stored image for this receipt; upload it again.")
    return FileResponse(path)
