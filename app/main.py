"""Expense claim extraction: the skeleton.

Upload one receipt image, Gemini reads it, the page lists the fields.
The tickets in docs/tickets/ add the rest of the claim flow.
"""
from __future__ import annotations

import logging
import math
import mimetypes
import os
import re
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, Strict

import bi_rates
import convert
import lists
import pdf_pages
import vision
import xlsx_writer

log = logging.getLogger(__name__)

APP_DIR = Path(__file__).parent
UPLOADS_DIR = APP_DIR / "uploads"
UPLOADS_DIR.mkdir(exist_ok=True)
OUTPUTS_DIR = APP_DIR / "outputs"
OUTPUTS_DIR.mkdir(exist_ok=True)
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"



def _stored_image(receipt_id: str) -> Path | None:
    """The stored upload of a receipt. An id outside the charset finds nothing, so no glob or path reaches the disk."""
    if not re.fullmatch(r"[A-Za-z0-9-]{1,64}", receipt_id):
        return None
    return next(iter(sorted(UPLOADS_DIR.glob(f"{receipt_id}.*"))), None)


app = FastAPI(title="Expense claim extraction")
# Requests whose Host is another machine are refused, which stops DNS-rebinding pages
# from driving the app.
ALLOWED_HOSTS = [h.strip() for h in os.environ.get("RECEIPT_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
                 if h.strip()]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)


@app.middleware("http")
async def limit_claim_body(request: Request, call_next):
    """A claim body over the limit is refused by its Content-Length, before it is read and parsed."""
    if request.url.path in ("/api/claims", "/api/claim"):
        length = request.headers.get("content-length", "0")
        if not length.isdigit() or int(length) > MAX_CLAIM_BODY_BYTES:
            return JSONResponse(status_code=413, content={"detail": "The claim request is too large."})
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """The framework's 422. A NaN or Infinity input is echoed as text, because JSON has no such number."""
    errors = jsonable_encoder(exc.errors(), custom_encoder={float: lambda f: f if math.isfinite(f) else str(f)})
    return JSONResponse(status_code=422, content={"detail": errors})


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (APP_DIR / "static" / "index.html").read_text(encoding="utf-8")


@app.get("/api/health")
def health() -> dict:
    cfg = vision.settings()
    return {"status": "ok", "model": cfg["model"], "gemini_key_set": bool(cfg["api_key"])}


@app.get("/api/categories")
def categories() -> list[str]:
    return lists.CATEGORIES


@app.get("/api/countries")
def countries() -> list[str]:
    return lists.COUNTRIES_OF_BOOKING


@app.get("/api/chargeable-options")
def chargeable_options() -> list[str]:
    return lists.CHARGEABLE_OPTIONS


@app.get("/api/lists")
def template_lists() -> dict:
    return {
        **lists.template_lists(),
        "office_currency": lists.OFFICE_CURRENCY,
        "descriptions": {category: lists.description_for(category) for category in lists.CATEGORIES},
    }


@app.get("/api/rates")
def rates(currency: str, year: int, month: int = Query(ge=1, le=12)) -> dict:
    """The claim month's Bank Indonesia Sell rate in IDR. Sync: Playwright's sync API refuses the event loop."""
    rule = {"basis": bi_rates.RATE_RULE_TEXT[bi_rates.RATE_RULE], "rule": bi_rates.RATE_RULE}
    if currency.strip().upper() == "IDR":
        return {"currency": "IDR", "year": year, "month": month, "sell_rate_idr": 1.0, "days": None, **rule}
    try:
        code = bi_rates.normalize_currency(currency)
    except bi_rates.UnsupportedCurrency as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        daily = bi_rates.daily_sell_rates(code, year, month)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not read Bank Indonesia's {currency} rate for "
                                                    f"{year:04d}-{month:02d}: {exc}") from exc
    return {"currency": code, "year": year, "month": month, "sell_rate_idr": bi_rates.apply_rule(daily),
            "days": len(daily), **rule}


@app.post("/api/extract")
async def extract(file: UploadFile = File(...)) -> dict:
    if not vision.settings()["api_key"]:
        raise HTTPException(status_code=500, detail=vision.MISSING_KEY)
    receipt_id = str(uuid.uuid4())
    data = await file.read()
    pages_read = None
    if pdf_pages.is_pdf(data):
        try:
            pages = pdf_pages.render_pages(data)
        except pdf_pages.PdfError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        stored = pdf_pages.png_bytes(pdf_pages.stack(pages))
        # Only the picture of the pages is kept; the PDF itself is never written.
        (UPLOADS_DIR / f"{receipt_id}.png").write_bytes(stored)
        if len(pages) == 1:
            images = [("image/png", stored)]
        else:
            images = [("image/png", pdf_pages.png_bytes(page)) for page in pages]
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

    return {
        "receipt_id": receipt_id,
        "image_url": f"/api/receipts/{receipt_id}/image",
        **extracted.as_dict(),
        "rendered_from_pdf": pages_read is not None,
        "pdf_pages_read": pages_read,
    }


@app.get("/api/receipts/{receipt_id}/image")
def receipt_image(receipt_id: str) -> FileResponse:
    """The stored receipt image."""
    path = _stored_image(receipt_id)
    if path:
        return FileResponse(path)
    raise HTTPException(status_code=404, detail="No stored image for this receipt; upload it again.")


def _currency_code(value: str) -> str:
    """A header currency: 3 letters A-Z after trimming, upper-casing and aliases such as RM."""
    if not re.fullmatch(r"[A-Z]{3}", convert.code(value)):
        raise ValueError("must be a 3-letter currency code")
    return value


CurrencyCode = Annotated[str, AfterValidator(_currency_code)]


# Request bounds. 100 items stays above the template's 54 rows: 55 to 100 items still reach the writer,
# whose capacity error is check 7's 500.
MAX_TEXT_LENGTH = 1000
MAX_ITEMS = 100
# The largest valid body (100 items, every text field 1000 four-byte characters) is about 6 MB.
MAX_CLAIM_BODY_BYTES = 8 * 1024 * 1024


class ClaimItemIn(BaseModel):
    model_config = ConfigDict(str_max_length=MAX_TEXT_LENGTH)
    receipt_id: str
    receipt_date: str
    description: str
    actual_currency: str
    # Strict refuses "55" and true; the float reaches column F unchanged.
    amount_actual: Annotated[float, Strict(), Field(allow_inf_nan=False)]
    category: str
    country_of_booking: str | None = None
    client: str | None = None
    project: str | None = None
    project_code: str | None = None
    chargeable: str | None = None
    chargeable_other_entity: str | None = None
    remarks: str | None = None


class ClaimsRequest(BaseModel):
    model_config = ConfigDict(str_max_length=MAX_TEXT_LENGTH)
    employee_name: str
    office: str
    claim_month: str
    target_currency: CurrencyCode = "SGD"
    payout_currency: CurrencyCode | None = None
    validated_by: str | None = None
    business_director: str | None = None
    director: str | None = None
    items: Annotated[list[ClaimItemIn], Field(max_length=MAX_ITEMS)]


class ClaimRequest(ClaimItemIn):
    employee_name: str
    office: str
    target_currency: CurrencyCode = "SGD"


def _claim_items(items: list[ClaimItemIn], employee_name: str, office: str,
                 target_currency: str) -> list[tuple[xlsx_writer.Claim, Path]]:
    """Checks 4 to 6 of the ticket, item by item: stored image, then date, then the template's lists."""
    out = []
    for item in items:
        image = _stored_image(item.receipt_id)
        if image is None:
            raise HTTPException(status_code=404,
                                detail=f"Receipt image not found for {item.receipt_id}; upload it again.")
        try:
            receipt_date = datetime.strptime(item.receipt_date, "%Y-%m-%d").date()
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="date must be YYYY-MM-DD") from exc
        fields = item.model_dump(include=set(ClaimItemIn.model_fields) - {"receipt_id", "receipt_date"})
        try:
            claim = xlsx_writer.Claim(employee_name=employee_name, office=office, receipt_date=receipt_date,
                                      target_currency=target_currency, **fields)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        out.append((claim, image))
    return out


def _claim_file_name(employee_name: str, tail: str) -> str:
    safe = re.sub(r"[\s/\\\x00-\x1f\x7f]", "-", employee_name)
    # At most 80 characters and 160 UTF-8 bytes: file systems refuse names over 255 bytes.
    safe = safe[:80].encode()[:160].decode(errors="ignore")
    return f"{safe}-{tail}.xlsx"


def _build_claim_file(name: str, items, header: xlsx_writer.ClaimHeader | None) -> Response:
    path = OUTPUTS_DIR / name
    if path.resolve().parent != OUTPUTS_DIR.resolve():
        raise HTTPException(status_code=422, detail="employee_name cannot be used as a file name.")
    # Built under a temporary name and renamed on success: a failure never touches an earlier claim
    # file, and a reader never sees a half-filled one.
    partial = OUTPUTS_DIR / f".{uuid.uuid4().hex}.xlsx"
    try:
        xlsx_writer.write_claims(lists.TEMPLATE_PATH, partial, items, header)
        content = partial.read_bytes()  # served from memory: a later build with the same name can replace the file
        os.replace(partial, path)
    except Exception as exc:
        partial.unlink(missing_ok=True)
        log.exception("claim file build failed")
        # Capacity and Bank Indonesia rate errors say what to fix, so their text goes back. A file or image
        # error (OSError, which includes Pillow's UnidentifiedImageError) can hold a server path: type only.
        reason = type(exc).__name__ if isinstance(exc, OSError) else str(exc) or type(exc).__name__
        raise HTTPException(status_code=500, detail=f"Could not build the claim file: {reason}") from exc
    quoted = quote(name)  # the Content-Disposition FileResponse would send
    disposition = f'attachment; filename="{name}"' if quoted == name else f"attachment; filename*=utf-8''{quoted}"
    return Response(content, media_type=XLSX_MEDIA_TYPE, headers={"content-disposition": disposition})


@app.post("/api/claims")
def create_claims(body: ClaimsRequest) -> Response:
    """The whole claim as one Excel file. Sync: a rate cache miss runs Playwright's sync API."""
    if not body.items:
        raise HTTPException(status_code=422, detail="At least one receipt is required.")
    try:
        year, month = (int(part) for part in body.claim_month.split("-"))
        header = xlsx_writer.ClaimHeader(body.employee_name, body.office, year, month, body.target_currency,
                                         body.payout_currency, body.validated_by, body.business_director,
                                         body.director)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"claim_month must be YYYY-MM: {exc}") from exc
    items = _claim_items(body.items, body.employee_name, body.office, body.target_currency)
    name = _claim_file_name(body.employee_name, f"{year:04d}-{month:02d}-{len(items)}receipts")
    return _build_claim_file(name, items, header)


@app.post("/api/claim")
def create_claim(body: ClaimRequest) -> Response:
    """One receipt as a claim file; month and payout currency come from the receipt and the office."""
    items = _claim_items([body], body.employee_name, body.office, body.target_currency)
    month = items[0][0].receipt_date.strftime("%Y-%m")
    name = _claim_file_name(body.employee_name, f"{month}-{body.receipt_id[:8]}")
    return _build_claim_file(name, items, None)
