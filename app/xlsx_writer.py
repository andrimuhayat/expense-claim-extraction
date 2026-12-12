"""The claim file: a copy of the template with the Expenses, Expenses_for_Glints and Receipt sheets filled.

Amounts are written as given; every converted value and total is an Excel formula over Expenses!H2:I9.
"""
from __future__ import annotations

import calendar
import re
import shutil
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.drawing.image import Image

import convert
import lists

FIRST_ROW, LAST_ROW = 12, 65
RATE_ROWS = 8  # Expenses!H2:I9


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
        if self.category not in lists.CATEGORIES:
            raise ValueError(f"'{self.category}' is not one of the template's fixed categories: {lists.CATEGORIES}")
        if self.chargeable and self.chargeable not in lists.CHARGEABLE_OPTIONS:
            raise ValueError(f"'{self.chargeable}' is not one of the template's fixed Chargeable? values: "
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
        self.target_currency = convert.code(self.target_currency)
        self.payout_currency = convert.code(
            self.payout_currency or lists.OFFICE_CURRENCY.get(self.office, self.target_currency))
        for code in (self.target_currency, self.payout_currency):
            if not re.fullmatch(r"[A-Z]{3}", code):  # the payout code sits inside a MATCH("...") formula
                raise ValueError(f"'{code}' is not a 3-letter currency code")

    @classmethod
    def from_first_claim(cls, claim: Claim) -> ClaimHeader:
        return cls(claim.employee_name, claim.office, claim.receipt_date.year, claim.receipt_date.month,
                   claim.target_currency)


def _rate_currencies(header: ClaimHeader, items: list[tuple[Claim, Path]]) -> list[str]:
    codes = [header.target_currency, header.payout_currency, *sorted({convert.code(c.actual_currency) for c, _ in items})]
    return list(dict.fromkeys(codes))


def _put(ws, ref: str, value) -> None:
    """Write a value; a string stays text, so "=HYPERLINK(...)" from a user never becomes a live formula."""
    cell = ws[ref]
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"


def _fill_claim_sheet(ws, header: ClaimHeader, items: list[tuple[Claim, Path]]) -> None:
    for row in ws.iter_rows(min_row=FIRST_ROW, max_row=LAST_ROW, max_col=ws.max_column):
        for cell in row:
            cell.value = None
    _put(ws, "D2", header.employee_name)
    _put(ws, "D3", header.payout_currency)
    _put(ws, "D4", calendar.month_name[header.claim_month])
    _put(ws, "D5", header.office)
    _put(ws, "D6", "In 'Receipt' tab")
    if header.validated_by is not None:
        _put(ws, "C68", header.validated_by or None)
    if header.business_director:
        _put(ws, "B75", header.business_director)
    if header.director:
        _put(ws, "D75", header.director)
    _put(ws, "G11", f"Amount in {header.target_currency}")
    _put(ws, "G67", f"Total {header.target_currency}")
    for i, (c, _) in enumerate(items):
        r = FIRST_ROW + i
        for column, value in zip("ABCDEF", (i + 1, c.receipt_date, c.description, c.country_of_booking,
                                            convert.code(c.actual_currency), c.amount_actual)):
            _put(ws, f"{column}{r}", value)


def _fit_image_to_cell(img, ws, row, column, margin=0.92):
    row_height_pt = ws.row_dimensions[row].height or 15.0
    col_width_units = ws.column_dimensions[column].width or 8.43
    max_height_px = row_height_pt * (96 / 72) * margin
    max_width_px = (col_width_units * 7 + 5) * margin
    scale = min(max_width_px / img.width, max_height_px / img.height, 1.0)
    img.width = int(img.width * scale)
    img.height = int(img.height * scale)


def _add_receipts(ws, items: list[tuple[Claim, Path]]) -> None:
    ws._images = []
    for i, (_, path) in enumerate(items):
        img = Image(str(path))  # an unreadable file raises here; the endpoints answer 500
        _fit_image_to_cell(img, ws, 11 + i, "B")
        ws.add_image(img, f"B{11 + i}")


def _widen(ws, columns: str) -> None:
    for letter in columns:
        longest = max((len(str(ws[f"{letter}{r}"].value)) for r in range(FIRST_ROW, LAST_ROW + 1)
                       if ws[f"{letter}{r}"].value is not None), default=0)
        needed = min(longest + 2, 120)
        dim = ws.column_dimensions[letter]
        current = dim.width if dim.customWidth else 8.43  # openpyxl reports 13 for a column with no width
        if needed > current:
            dim.width = needed


def write_claims(template_path, output_path, items: list[tuple[Claim, Path]],
                 header: ClaimHeader | None = None) -> Path:
    if not items:
        raise ValueError("write_claims needs at least one (Claim, receipt_image_path) item")
    if len(items) > LAST_ROW - FIRST_ROW + 1:
        raise ValueError(f"{len(items)} claims exceed the template's data range (rows 12-65, 54 max)")
    header = header or ClaimHeader.from_first_claim(items[0][0])
    currencies = _rate_currencies(header, items)
    if len(currencies) > RATE_ROWS:
        raise ValueError(f"{len(currencies)} currencies need rates, but the template's rate table (H2:I9) holds 8.")
    output_path = Path(output_path)
    try:
        shutil.copyfile(template_path, output_path)
        _fill(output_path, header, items, currencies)
    except Exception:
        output_path.unlink(missing_ok=True)  # a half-filled copy of the template is no claim file
        raise
    return output_path


def _fill(output_path: Path, header: ClaimHeader, items: list[tuple[Claim, Path]], currencies: list[str]) -> None:
    wb = load_workbook(output_path)
    ws = wb["Expenses"]
    _fill_claim_sheet(ws, header, items)
    for i, (c, _) in enumerate(items):
        r = FIRST_ROW + i
        ws[f"G{r}"] = f'=IF(E{r}="","",F{r}/INDEX($I$2:$I$9,MATCH(E{r},$H$2:$H$9,0)))'
        for column, value in zip("HIJKLMN", (c.category, c.client, c.project, c.project_code, c.chargeable,
                                             c.chargeable_other_entity, c.remarks)):
            _put(ws, f"{column}{r}", value)
    _widen(ws, "IJKMN")
    ws["H1"] = None
    for r in range(2, 2 + RATE_ROWS):
        ws[f"H{r}"] = ws[f"I{r}"] = None
    for r, cur in enumerate(currencies, start=2):
        _put(ws, f"H{r}", cur)
        ws[f"I{r}"] = 1 if cur == header.target_currency else convert.rate_per_target(
            cur, header.target_currency, header.claim_year, header.claim_month)
        ws[f"I{r}"].number_format = "#,##0.0000"
    if "Expenses_for_Glints" in wb.sheetnames:
        g = wb["Expenses_for_Glints"]
        _fill_claim_sheet(g, header, items)
        _put(g, "H11", f"Amount in {header.payout_currency}")
        _put(g, "H67", f"Total {header.payout_currency}")
        for i, (c, _) in enumerate(items):
            r = FIRST_ROW + i
            g[f"G{r}"] = (f'=IF(E{r}="","",F{r}/INDEX(Expenses!$I$2:$I$9,'
                          f'MATCH(E{r},Expenses!$H$2:$H$9,0)))')
            g[f"H{r}"] = (f'=IF(G{r}="","",G{r}*INDEX(Expenses!$I$2:$I$9,'
                          f'MATCH("{header.payout_currency}",Expenses!$H$2:$H$9,0)))')
            for column, value in zip("IJKLMNO", (c.client, c.client, c.project, c.project_code, c.chargeable,
                                                 c.chargeable_other_entity, c.remarks)):
                _put(g, f"{column}{r}", value)
        _widen(g, "IJKLNO")
    _add_receipts(wb["Receipt"], items)
    wb.save(output_path)


def write_claim(template_path, output_path, claim: Claim, receipt_image_path: Path,
                header: ClaimHeader | None = None) -> Path:
    return write_claims(template_path, output_path, [(claim, receipt_image_path)], header)
