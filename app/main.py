"""Expense claim extraction: the skeleton.

Upload one receipt image, Gemini reads it, the page lists the fields.
The tickets in docs/tickets/ add the rest of the claim flow.
"""
from __future__ import annotations

import mimetypes
import os
import re
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

import bi_rates
import lists
import pdf_pages
import vision
import xlsx_writer

APP_DIR = Path(__file__).parent
UPLOADS_DIR = APP_DIR / "uploads"
UPLOADS_DIR.mkdir(exist_ok=True)
OUTPUTS_DIR = APP_DIR / "outputs"
OUTPUTS_DIR.mkdir(exist_ok=True)

_RECEIPT_ID = re.compile(r"[A-Za-z0-9-]{1,64}")
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_UNSAFE_FILE_CHARS = re.compile(r"[/\\\x00-\x1f\"]")

app = FastAPI(title="Expense claim extraction")
# Requests whose Host is another machine are refused, which stops DNS-rebinding pages
# from driving the app.
ALLOWED_HOSTS = [h.strip() for h in os.environ.get("RECEIPT_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
                 if h.strip()]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (APP_DIR / "static" / "index.html").read_text(encoding="utf-8")


@app.get("/api/health")
def health() -> dict:
    cfg = vision.settings()
    return {"status": "ok", "model": cfg["model"], "gemini_key_set": bool(cfg["api_key"])}


@app.get("/api/categories")
def categories() -> list[str]:
    return list(lists.CATEGORIES)


@app.get("/api/countries")
def countries() -> list[str]:
    return list(lists.COUNTRIES_OF_BOOKING)


@app.get("/api/chargeable-options")
def chargeable_options() -> list[str]:
    return list(lists.CHARGEABLE_OPTIONS)


@app.get("/api/lists")
def template_lists() -> dict:
    return lists.all_lists()


@app.post("/api/extract")
async def extract(file: UploadFile = File(...)) -> dict:
    if not vision.settings()["api_key"]:
        raise HTTPException(status_code=500, detail=vision.MISSING_KEY)
    receipt_id = str(uuid.uuid4())
    data = await file.read()
    pages_read = None
    if pdf_pages.is_pdf(data):
        # Only the stacked picture is stored; the PDF itself never reaches the disk.
        try:
            pages = pdf_pages.render_pages(data)
        except pdf_pages.PdfError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        stored = pdf_pages.png_bytes(pdf_pages.stack(pages))
        (UPLOADS_DIR / f"{receipt_id}.png").write_bytes(stored)
        images = ([("image/png", stored)] if len(pages) == 1
                  else [("image/png", pdf_pages.png_bytes(page)) for page in pages])
        pages_read = len(pages)
    else:
        suffix = Path(file.filename or "receipt.jpg").suffix or ".jpg"
        (UPLOADS_DIR / f"{receipt_id}{suffix}").write_bytes(data)
        media_type = mimetypes.guess_type(f"receipt{suffix}")[0] or "image/jpeg"
        images = [(media_type, data)]
    try:
        extracted = vision.extract_receipt_images(images)
    except vision.ExtractionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return {"receipt_id": receipt_id, "image_url": f"/api/receipts/{receipt_id}/image", **extracted.as_dict(),
            "rendered_from_pdf": pages_read is not None, "pdf_pages_read": pages_read}


def _stored_image(receipt_id: str) -> Path | None:
    """The stored upload of a receipt, or None. Only ids of letters, digits and hyphens reach the glob."""
    if not _RECEIPT_ID.fullmatch(receipt_id):
        return None
    matches = sorted(UPLOADS_DIR.glob(f"{receipt_id}.*"))
    return matches[0] if matches else None


@app.get("/api/receipts/{receipt_id}/image")
def receipt_image(receipt_id: str) -> FileResponse:
    """The stored receipt image. An id with other characters finds nothing."""
    stored = _stored_image(receipt_id)
    if stored:
        return FileResponse(stored)
    raise HTTPException(status_code=404, detail="No stored image for this receipt; upload it again.")


@app.get("/api/rates")
def rates(currency: str, year: int, month: int) -> dict:
    """The claim month's Bank Indonesia Sell rate, in IDR per 1 unit of the currency."""
    basis = {"basis": bi_rates.RATE_RULE_TEXT[bi_rates.RATE_RULE], "rule": bi_rates.RATE_RULE}
    if currency.upper() == "IDR":
        return {"currency": "IDR", "year": year, "month": month, "sell_rate_idr": 1.0, "days": None, **basis}
    try:
        code = bi_rates.normalize_currency(currency)
        daily = bi_rates.daily_sell_rates(code, year, month)
    except bi_rates.UnsupportedCurrency as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Could not read Bank Indonesia's {currency} rate for {year:04d}-{month:02d}: {exc}",
        ) from exc
    return {"currency": code, "year": year, "month": month, "sell_rate_idr": bi_rates.apply_rule(daily),
            "days": len(daily), **basis}


class ClaimItemIn(BaseModel):
    receipt_id: str
    receipt_date: str
    description: str
    actual_currency: str
    amount_actual: float
    category: str
    country_of_booking: str | None = None
    client: str | None = None
    project: str | None = None
    project_code: str | None = None
    chargeable: str | None = None
    chargeable_other_entity: str | None = None
    remarks: str | None = None


class ClaimRequest(BaseModel):
    employee_name: str
    office: str
    claim_month: str
    target_currency: str = "SGD"
    payout_currency: str | None = None
    validated_by: str | None = None
    business_director: str | None = None
    director: str | None = None
    items: list[ClaimItemIn]


class SingleClaimRequest(ClaimItemIn):
    employee_name: str
    office: str
    target_currency: str = "SGD"


def _claim_item(item: ClaimItemIn, employee_name: str, office: str, target_currency: str):
    """One request item as (Claim, stored image path). Checks 4, 5 and 6 of the ticket, in that order."""
    image = _stored_image(item.receipt_id)
    if image is None:
        raise HTTPException(status_code=404,
                            detail=f"Receipt image not found for {item.receipt_id}; upload it again.")
    try:
        receipt_date = datetime.strptime(item.receipt_date, "%Y-%m-%d").date()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="date must be YYYY-MM-DD") from exc
    try:
        claim = xlsx_writer.Claim(
            employee_name=employee_name, office=office, receipt_date=receipt_date, description=item.description,
            actual_currency=item.actual_currency, amount_actual=item.amount_actual, category=item.category,
            target_currency=target_currency, country_of_booking=item.country_of_booking, client=item.client,
            project=item.project, project_code=item.project_code, chargeable=item.chargeable,
            chargeable_other_entity=item.chargeable_other_entity, remarks=item.remarks)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return claim, image


def _claim_file(items, header, file_name: str) -> FileResponse:
    """Write the claim into app/outputs/ and answer with it as a download."""
    name = _UNSAFE_FILE_CHARS.sub("-", file_name)
    path = OUTPUTS_DIR / f"{uuid.uuid4().hex[:12]}-{name}"  # unique on disk: concurrent downloads never share a file
    try:
        if path.resolve().parent != OUTPUTS_DIR.resolve():
            raise ValueError("the file name leaves the outputs folder")
        xlsx_writer.write_claims(lists.TEMPLATE_PATH, path, items, header)
    except Exception as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Could not build the claim file: {exc}") from exc
    return FileResponse(path, media_type=XLSX_MEDIA_TYPE, filename=name)


@app.post("/api/claims")
def build_claim(body: ClaimRequest) -> FileResponse:
    """The whole claim as one Excel file in the company template."""
    if not body.items:
        raise HTTPException(status_code=422, detail="At least one receipt is required.")
    try:
        year_text, month_text = body.claim_month.split("-")
        header = xlsx_writer.ClaimHeader(
            employee_name=body.employee_name, office=body.office, claim_year=int(year_text),
            claim_month=int(month_text), target_currency=body.target_currency,
            payout_currency=body.payout_currency, validated_by=body.validated_by,
            business_director=body.business_director, director=body.director)
    except xlsx_writer.InvalidCurrency as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"claim_month must be YYYY-MM: {exc}") from exc
    items = [_claim_item(item, body.employee_name, body.office, body.target_currency) for item in body.items]
    employee = body.employee_name.replace(" ", "-")
    return _claim_file(items, header, f"{employee}-{body.claim_month}-{len(items)}receipts.xlsx")


@app.post("/api/claim")
def build_single_claim(body: SingleClaimRequest) -> FileResponse:
    """One receipt as an Excel file. The header comes from the claim itself."""
    claim, image = _claim_item(body, body.employee_name, body.office, body.target_currency)
    employee = body.employee_name.replace(" ", "-")
    month = claim.receipt_date.strftime("%Y-%m")
    return _claim_file([(claim, image)], None, f"{employee}-{month}-{body.receipt_id[:8]}.xlsx")
