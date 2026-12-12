"""Claim file routes: POST /api/claims (the whole claim) and POST /api/claim (one receipt) return the Excel file."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Callable

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

import lists
import xlsx_writer
from api import receipts

APP_DIR = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = APP_DIR / "outputs"
OUTPUTS_DIR.mkdir(exist_ok=True)

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_TO_HYPHEN = str.maketrans(" /\\", "---")   # spaces and path separators

router = APIRouter()


class ClaimItemBody(BaseModel):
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


class ClaimsBody(BaseModel):
    employee_name: str
    office: str
    claim_month: str
    target_currency: str = "SGD"
    payout_currency: str | None = None
    validated_by: str | None = None
    business_director: str | None = None
    director: str | None = None
    items: list[ClaimItemBody]


class SingleClaimBody(ClaimItemBody):
    employee_name: str
    office: str
    target_currency: str = "SGD"


def claim_file_name(employee_name: str, year_month: str, tail: str) -> str:
    """Spaces and path separators become hyphens, so the file always lands in OUTPUTS_DIR."""
    return f"{employee_name.translate(_TO_HYPHEN)}-{year_month}-{tail}.xlsx"


@router.post("/api/claims")
def build_claims(body: ClaimsBody) -> FileResponse:
    """A plain def: FastAPI runs it in a thread, where Playwright's sync API may fetch a month's rates."""
    if not body.items:
        raise HTTPException(status_code=422, detail="At least one receipt is required.")
    try:
        year, month = (int(part) for part in body.claim_month.split("-"))
        header = xlsx_writer.ClaimHeader(body.employee_name, body.office, year, month, body.target_currency,
                                         body.payout_currency, body.validated_by, body.business_director,
                                         body.director)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"claim_month must be YYYY-MM: {exc}") from exc
    items = [_checked_item(item, body.employee_name, body.office, body.target_currency) for item in body.items]
    name = claim_file_name(body.employee_name, body.claim_month, f"{len(items)}receipts")
    return _file_response(name, lambda path: xlsx_writer.write_claims(lists.TEMPLATE_PATH, path, items, header))


@router.post("/api/claim")
def build_claim(body: SingleClaimBody) -> FileResponse:
    """One receipt; the header comes from the claim, so the month is the receipt's and the payout the office's."""
    claim, image = _checked_item(body, body.employee_name, body.office, body.target_currency)
    name = claim_file_name(body.employee_name, claim.receipt_date.strftime("%Y-%m"), body.receipt_id[:8])
    return _file_response(name, lambda path: xlsx_writer.write_claim(lists.TEMPLATE_PATH, path, claim, image))


def _checked_item(item: ClaimItemBody, employee_name: str, office: str,
                  target_currency: str) -> tuple[xlsx_writer.Claim, Path]:
    """Checks 4, 5 and 6 of one item, in that order: its stored image, its date, then the template's lists."""
    path = receipts.find_stored_image(item.receipt_id)
    if path is None:
        raise HTTPException(status_code=404, detail=f"Receipt image not found for {item.receipt_id}; upload it again.")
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
    except xlsx_writer.InvalidClaim as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return claim, path


def _file_response(name: str, build: Callable[[Path], object]) -> FileResponse:
    """Check 7: any failure while the writer builds the file answers 500."""
    path = OUTPUTS_DIR / name
    try:
        OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
        build(path)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not build the claim file: {exc}") from exc
    return FileResponse(path, media_type=XLSX_MEDIA_TYPE, filename=name)
