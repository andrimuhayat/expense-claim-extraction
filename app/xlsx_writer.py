"""The claim file writer: fills a copy of the claim template; the template itself is never written."""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.drawing.image import Image

import convert
import lists

FIRST_ROW = 12
LAST_ROW = 65
MAX_ITEMS = 54
RATE_ROWS = 8           # Expenses!H2:I9
RATE_FORMAT = "#,##0.0000"
DEFAULT_COLUMN_WIDTH = 8.43   # Excel's width for a column the template does not set
MAX_COLUMN_WIDTH = 120
RECEIPT_FIRST_ROW = 11
# Not calendar.month_name, which follows the process locale.
MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
               "October", "November", "December")


class InvalidClaim(ValueError):
    """A claim, its header or its item list that the template cannot hold."""


@dataclass(frozen=True)
class Claim:
    employee_name: str
    office: str
    receipt_date: date
    description: str
    actual_currency: str
    amount_actual: float
    category: str
    target_currency: str = "SGD"
    country_of_booking: str | None = None
    client: str | None = None
    project: str | None = None
    project_code: str | None = None
    chargeable: str | None = None
    chargeable_other_entity: str | None = None
    remarks: str | None = None

    def __post_init__(self) -> None:
        if self.category not in lists.CATEGORIES:
            raise InvalidClaim(f"'{self.category}' is not one of the template's fixed categories: {lists.CATEGORIES}")
        if self.chargeable and self.chargeable not in lists.CHARGEABLE_OPTIONS:
            raise InvalidClaim(f"'{self.chargeable}' is not one of the template's fixed Chargeable? values: "
                               f"{lists.CHARGEABLE_OPTIONS}")


@dataclass(frozen=True)
class ClaimHeader:
    employee_name: str
    office: str
    claim_year: int
    claim_month: int
    target_currency: str = "SGD"
    payout_currency: str | None = None
    validated_by: str | None = None
    business_director: str | None = None
    director: str | None = None

    def __post_init__(self) -> None:
        if not 1 <= self.claim_month <= 12:
            raise InvalidClaim(f"claim month must be 1-12, got {self.claim_month}")
        object.__setattr__(self, "target_currency", convert.code(self.target_currency))
        object.__setattr__(self, "payout_currency", convert.code(
            self.payout_currency or lists.OFFICE_CURRENCY.get(self.office, self.target_currency)))

    @classmethod
    def from_first_claim(cls, claim: Claim) -> ClaimHeader:
        return cls(claim.employee_name, claim.office, claim.receipt_date.year, claim.receipt_date.month,
                   claim.target_currency)


def write_claims(template_path: str | Path, output_path: str | Path, items: list[tuple[Claim, str | Path]],
                 header: ClaimHeader | None = None) -> Path:
    """Copies the template to output_path and fills the copy: header, sign-off, one row per item."""
    if not items:
        raise InvalidClaim("write_claims needs at least one (Claim, receipt_image_path) item")
    if len(items) > MAX_ITEMS:
        raise InvalidClaim(f"{len(items)} claims exceed the template's data range "
                           f"(rows {FIRST_ROW}-{LAST_ROW}, {MAX_ITEMS} max)")
    header = header or ClaimHeader.from_first_claim(items[0][0])
    claims = [claim for claim, _ in items]
    rates = _rates(header, claims)
    images = [Image(path) for _, path in items]   # an unreadable image raises here, before any file exists
    shutil.copyfile(template_path, output_path)
    wb = load_workbook(output_path)
    _fill_data_sheet(wb["Expenses"], header, claims, client_sheet=False)
    _fill_rate_table(wb["Expenses"], rates)
    _widen_columns(wb["Expenses"], "IJKMN")
    if "Expenses_for_Glints" in wb.sheetnames:
        _fill_data_sheet(wb["Expenses_for_Glints"], header, claims, client_sheet=True)
        _widen_columns(wb["Expenses_for_Glints"], "IJKLNO")
    _place_images(wb["Receipt"], images)
    wb.save(output_path)
    return Path(output_path)


def write_claim(template_path: str | Path, output_path: str | Path, claim: Claim, receipt_image_path: str | Path,
                header: ClaimHeader | None = None) -> Path:
    return write_claims(template_path, output_path, [(claim, receipt_image_path)], header)


def rate_per_target(currency: str, target: str, year: int, month: int) -> float:
    """Units of currency per 1 target at the claim month's rate; read at call time so tests can replace it."""
    return convert.rate_per_target(currency, target, year, month)


def _rates(header: ClaimHeader, claims: list[Claim]) -> list[tuple[str, float]]:
    """The rate table rows: target, payout, then the receipts' currencies A to Z, each once."""
    codes = list(dict.fromkeys([header.target_currency, header.payout_currency,
                                *sorted({convert.code(claim.actual_currency) for claim in claims})]))
    if len(codes) > RATE_ROWS:
        raise InvalidClaim(f"{len(codes)} currencies need rates, but the template's rate table (H2:I9) "
                           f"holds {RATE_ROWS}.")
    return [(code, 1 if code == header.target_currency
             else rate_per_target(code, header.target_currency, header.claim_year, header.claim_month))
            for code in codes]


def _fill_rate_table(ws, rates: list[tuple[str, float]]) -> None:
    ws["H1"] = None
    for r in range(2, 2 + RATE_ROWS):
        ws[f"H{r}"] = ws[f"I{r}"] = None
    for r, (code, rate) in enumerate(rates, start=2):
        ws[f"H{r}"] = code
        ws[f"I{r}"] = rate
        ws[f"I{r}"].number_format = RATE_FORMAT


def _fill_data_sheet(ws, header: ClaimHeader, claims: list[Claim], client_sheet: bool) -> None:
    for row in ws.iter_rows(min_row=FIRST_ROW, max_row=LAST_ROW, max_col=ws.max_column):
        for cell in row:
            cell.value = None
    for ref, value in (("D2", header.employee_name), ("D3", header.payout_currency),
                       ("D4", MONTH_NAMES[header.claim_month - 1]), ("D5", header.office), ("D6", "In 'Receipt' tab")):
        _put_text(ws[ref], value)
    if header.validated_by is not None:
        _put_text(ws["C68"], header.validated_by or None)
    if header.business_director:
        _put_text(ws["B75"], header.business_director)
    if header.director:
        _put_text(ws["D75"], header.director)
    ws["G11"] = f"Amount in {header.target_currency}"
    ws["G67"] = f"Total {header.target_currency}"
    if client_sheet:
        ws["H11"] = f"Amount in {header.payout_currency}"
        ws["H67"] = f"Total {header.payout_currency}"
    rates = "Expenses!" if client_sheet else ""
    for i, claim in enumerate(claims):
        r = FIRST_ROW + i
        values = [i + 1, claim.receipt_date, claim.description, claim.country_of_booking,
                  convert.code(claim.actual_currency), claim.amount_actual, None]
        values += [None, claim.client] if client_sheet else [claim.category]
        values += [claim.client, claim.project, claim.project_code, claim.chargeable, claim.chargeable_other_entity,
                   claim.remarks]
        for column, value in enumerate(values, start=1):
            _put_text(ws.cell(r, column), value)
        ws[f"G{r}"] = f'=IF(E{r}="","",F{r}/INDEX({rates}$I$2:$I$9,MATCH(E{r},{rates}$H$2:$H$9,0)))'
        if client_sheet:
            ws[f"H{r}"] = (f'=IF(G{r}="","",G{r}*INDEX(Expenses!$I$2:$I$9,'
                           f'MATCH("{header.payout_currency}",Expenses!$H$2:$H$9,0)))')


def _put_text(cell, value) -> None:
    """openpyxl would store text that starts with "=" as a formula; text from a claim stays text."""
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"


def _widen_columns(ws, letters: str) -> None:
    """Widens each free-text column to its longest value in the data rows; never narrows one."""
    for letter in letters:
        cells = ws[f"{letter}{FIRST_ROW}:{letter}{LAST_ROW}"]
        needed = min(max((len(str(c.value)) for (c,) in cells if c.value is not None), default=0) + 2,
                     MAX_COLUMN_WIDTH)
        # Indexing a column the template does not set would create and save a width-13 entry.
        current = (ws.column_dimensions[letter].width or DEFAULT_COLUMN_WIDTH
                   if letter in ws.column_dimensions else DEFAULT_COLUMN_WIDTH)
        if needed > current:
            ws.column_dimensions[letter].width = needed


def _place_images(ws, images: list[Image]) -> None:
    """Receipt No. i + 1 at B(11 + i), fitted to its cell; images already on the sheet are removed."""
    ws._images.clear()   # openpyxl offers no public way to remove an image
    for i, img in enumerate(images):
        row = RECEIPT_FIRST_ROW + i
        _fit_image_to_cell(img, ws, row, "B")
        ws.add_image(img, f"B{row}")


def _fit_image_to_cell(img, ws, row, column, margin=0.92):
    row_height_pt   = ws.row_dimensions[row].height or 15.0
    col_width_units = ws.column_dimensions[column].width or 8.43
    max_height_px = row_height_pt * (96 / 72) * margin
    max_width_px  = (col_width_units * 7 + 5) * margin
    scale = min(max_width_px / img.width, max_height_px / img.height, 1.0)
    img.width  = int(img.width * scale)
    img.height = int(img.height * scale)
