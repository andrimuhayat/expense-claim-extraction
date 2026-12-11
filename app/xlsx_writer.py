"""Writes a claim into a copy of the company's claim template.

The template file is never modified: the writer copies it, then fills the copy. Amounts are
floats because the ticket fixes them; the writer does no money arithmetic (column G and the
totals in row 66 are Excel formulas).
"""
from __future__ import annotations

import calendar
import re
import shutil
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import openpyxl
from openpyxl.drawing.image import Image

import convert
import lists

FIRST_ROW = 12
LAST_ROW = 65
MAX_ITEMS = LAST_ROW - FIRST_ROW + 1
GLINTS = "Expenses_for_Glints"
_CURRENCY_CODE = re.compile(r"[A-Z]{3}")
RATE_ROWS = 8
RATE_FORMAT = "#,##0.0000"
DEFAULT_WIDTH = 8.43
MAX_WIDTH = 120
FREE_TEXT_COLUMNS = {"Expenses": "IJKMN", GLINTS: "IJKLNO"}


class InvalidCurrency(ValueError):
    """A currency code that is not three letters; it never reaches a cell or a formula."""


def _checked_code(currency) -> str:
    """The code through convert.code (strip, upper-case, RM to MYR), or InvalidCurrency."""
    code = convert.code(currency)
    if not _CURRENCY_CODE.fullmatch(code):
        raise InvalidCurrency(f"'{currency}' is not a three-letter currency code, such as SGD")
    return code


@dataclass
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
        _checked_code(self.actual_currency)
        _checked_code(self.target_currency)
        if self.category not in lists.CATEGORIES:
            raise ValueError(f"'{self.category}' is not one of the template's fixed categories: {lists.CATEGORIES}")
        if self.chargeable and self.chargeable not in lists.CHARGEABLE_OPTIONS:
            raise ValueError(
                f"'{self.chargeable}' is not one of the template's fixed Chargeable? values: "
                f"{lists.CHARGEABLE_OPTIONS}")


@dataclass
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
            raise ValueError(f"claim month must be 1-12, got {self.claim_month}")
        self.target_currency = _checked_code(self.target_currency)
        self.payout_currency = _checked_code(
            self.payout_currency or lists.OFFICE_CURRENCY.get(self.office, self.target_currency))

    @classmethod
    def from_first_claim(cls, claim: Claim) -> "ClaimHeader":
        return cls(claim.employee_name, claim.office, claim.receipt_date.year, claim.receipt_date.month,
                   target_currency=claim.target_currency)


def _text(value):
    return value if value not in ("", None) else None


def _put(cell, value, formula: bool = False) -> None:
    """Set a cell. Text from the user or the model that starts with "=" is stored as text, never as a formula."""
    cell.value = value
    if not formula and isinstance(value, str) and value.startswith("="):
        cell.data_type = "s"


def _clear_rows(ws) -> None:
    for row in ws.iter_rows(min_row=FIRST_ROW, max_row=LAST_ROW, min_col=1, max_col=ws.max_column):
        for cell in row:
            cell.value = None


def _fill_header(ws, header: ClaimHeader) -> None:
    _put(ws["D2"], header.employee_name)
    _put(ws["D3"], header.payout_currency)
    _put(ws["D4"], calendar.month_name[header.claim_month])
    _put(ws["D5"], header.office)
    _put(ws["D6"], "In 'Receipt' tab")
    if header.validated_by is not None:
        _put(ws["C68"], _text(header.validated_by))
    if header.business_director:
        _put(ws["B75"], header.business_director)
    if header.director:
        _put(ws["D75"], header.director)
    _put(ws["G11"], f"Amount in {header.target_currency}")
    _put(ws["G67"], f"Total {header.target_currency}")


def _fill_expenses(ws, items) -> None:
    for i, (claim, _image) in enumerate(items):
        row = FIRST_ROW + i
        values = [i + 1, claim.receipt_date, claim.description, _text(claim.country_of_booking),
                  convert.code(claim.actual_currency), claim.amount_actual,
                  f'=IF(E{row}="","",F{row}/INDEX($I$2:$I$9,MATCH(E{row},$H$2:$H$9,0)))',
                  claim.category, _text(claim.client), _text(claim.project), _text(claim.project_code),
                  _text(claim.chargeable), _text(claim.chargeable_other_entity), _text(claim.remarks)]
        for column, value in enumerate(values, start=1):
            _put(ws.cell(row, column), value, formula=column == 7)


def _fill_glints(ws, items, header: ClaimHeader) -> None:
    _put(ws["H11"], f"Amount in {header.payout_currency}")
    _put(ws["H67"], f"Total {header.payout_currency}")
    for i, (claim, _image) in enumerate(items):
        row = FIRST_ROW + i
        values = [i + 1, claim.receipt_date, claim.description, _text(claim.country_of_booking),
                  convert.code(claim.actual_currency), claim.amount_actual,
                  f'=IF(E{row}="","",F{row}/INDEX(Expenses!$I$2:$I$9,MATCH(E{row},Expenses!$H$2:$H$9,0)))',
                  f'=IF(G{row}="","",G{row}*INDEX(Expenses!$I$2:$I$9,'
                  f'MATCH("{header.payout_currency}",Expenses!$H$2:$H$9,0)))',
                  _text(claim.client), _text(claim.client), _text(claim.project), _text(claim.project_code),
                  _text(claim.chargeable), _text(claim.chargeable_other_entity), _text(claim.remarks)]
        for column, value in enumerate(values, start=1):
            _put(ws.cell(row, column), value, formula=column in (7, 8))


def _widen_free_text_columns(ws, letters: str) -> None:
    """Widen a column to its longest value plus 2 (at most 120); never narrower than it is."""
    for letter in letters:
        longest = max((len(str(c.value)) for (c,) in ws.iter_rows(min_row=FIRST_ROW, max_row=LAST_ROW,
                      min_col=ws[f"{letter}1"].column, max_col=ws[f"{letter}1"].column) if c.value is not None),
                      default=0)
        dim = ws.column_dimensions[letter]
        current = dim.width if dim.customWidth else DEFAULT_WIDTH
        needed = min(longest + 2, MAX_WIDTH)
        if needed > current:
            dim.width = needed


def _fit_image_to_cell(img, ws, row, column, margin=0.92):
    """Scale the image to fit inside its cell, aspect ratio kept, never enlarged."""
    row_height_pt = ws.row_dimensions[row].height or 15.0
    col_width_units = ws.column_dimensions[column].width or 8.43
    max_height_px = row_height_pt * (96 / 72) * margin
    max_width_px = (col_width_units * 7 + 5) * margin
    scale = min(max_width_px / img.width, max_height_px / img.height, 1.0)
    img.width = int(img.width * scale)
    img.height = int(img.height * scale)


def _place_receipts(ws, items) -> None:
    """Receipt No. i + 1 sits on Receipt row 11 + i, anchored at the cell's top-left corner."""
    ws._images = []
    for i, (_claim, image_path) in enumerate(items):
        row = 11 + i
        img = Image(str(image_path))
        _fit_image_to_cell(img, ws, row, "B")
        ws.add_image(img, f"B{row}")


def _rate_rows(items, header: ClaimHeader) -> list[tuple[str, float]]:
    """(currency, units per 1 target currency): target, payout, then the receipts' currencies A-Z."""
    codes = [header.target_currency]
    for currency in [header.payout_currency] + sorted({convert.code(c.actual_currency) for c, _ in items}):
        if currency not in codes:
            codes.append(currency)
    if len(codes) > RATE_ROWS:
        raise ValueError(f"{len(codes)} currencies need rates, but the template's rate table (H2:I9) holds "
                         f"{RATE_ROWS}.")
    return [(c, 1 if c == header.target_currency else
             convert.rate_per_target(c, header.target_currency, header.claim_year, header.claim_month))
            for c in codes]


def _fill_rates(ws, rows) -> None:
    ws["H1"] = None
    for row in range(2, 2 + RATE_ROWS):
        ws.cell(row, 8).value = None
        ws.cell(row, 9).value = None
    for row, (currency, rate) in enumerate(rows, start=2):
        _put(ws.cell(row, 8), currency)
        _put(ws.cell(row, 9), rate)
        ws.cell(row, 9).number_format = RATE_FORMAT


def write_claims(template_path, output_path, items, header: ClaimHeader | None = None) -> Path:
    """Fill a copy of the template with one row per (Claim, receipt_image_path) item."""
    if not items:
        raise ValueError("write_claims needs at least one (Claim, receipt_image_path) item")
    if len(items) > MAX_ITEMS:
        raise ValueError(f"{len(items)} claims exceed the template's data range (rows {FIRST_ROW}-{LAST_ROW}, "
                         f"{MAX_ITEMS} max)")
    header = header or ClaimHeader.from_first_claim(items[0][0])
    rates = _rate_rows(items, header)
    output_path = Path(output_path)
    shutil.copyfile(template_path, output_path)
    workbook = openpyxl.load_workbook(output_path)
    sheets = [workbook["Expenses"]] + ([workbook[GLINTS]] if GLINTS in workbook.sheetnames else [])
    for ws in sheets:
        _clear_rows(ws)
        _fill_header(ws, header)
    _fill_rates(workbook["Expenses"], rates)
    _fill_expenses(workbook["Expenses"], items)
    if GLINTS in workbook.sheetnames:
        _fill_glints(workbook[GLINTS], items, header)
    _place_receipts(workbook["Receipt"], items)
    for ws in sheets:
        _widen_free_text_columns(ws, FREE_TEXT_COLUMNS[ws.title])
    workbook.save(output_path)
    return output_path


def write_claim(template_path, output_path, claim: Claim, receipt_image_path, header: ClaimHeader | None = None) -> Path:
    return write_claims(template_path, output_path, [(claim, receipt_image_path)], header)
