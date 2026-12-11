"""The claim template's dropdown lists: one source for the page, the parser and the writer."""
from __future__ import annotations

import functools
from pathlib import Path

from openpyxl import load_workbook

TEMPLATE_PATH = Path(__file__).parent.parent / "template" / "expense-claim-template.xlsx"

# Lists!B2:B30 of the template. Cell B29 reads "Stationery " there; the trailing space is dropped.
CATEGORIES = [
    "Supplies", "Staff Entertainment", "Travel", "Postage", "Receptions",
    "Marketing", "Training", "Telecom", "Software", "Hotel",
    "Printing & Stationery", "Insurance", "Fixed Assets", "Meal",
    "Transportation fee", "Food", "Taxi", "Travel insurance", "E-sim",
    "Flight", "Laptop", "Laptop delivery", "Phone", "Headset",
    "Laptop insurance", "Gift", "Coffee", "Stationery", "Office equipment",
]

# The data validation of Expenses!D12:D65.
COUNTRIES_OF_BOOKING = [
    "United States", "Indonesia", "Malaysia", "Singapore", "Vietnam",
    "Thailand", "Philippines", "India", "Japan", "China", "Hong Kong",
    "Australia", "United Kingdom", "France", "Germany",
]

# The data validation of Expenses!L12:L65.
CHARGEABLE_OPTIONS = ["Yes to client", "Yes to other entity", "No"]

OFFICE_CURRENCY = {"ID": "IDR", "MY": "MYR", "SG": "SGD"}

_TRANSPORT = {"Taxi", "Transportation fee", "Travel"}
_MEALS = {"Meal", "Food", "Coffee"}


def description_for(category: str) -> str:
    """The claim description (column C) that belongs to a category (column H)."""
    if category in _TRANSPORT:
        return "Transport"
    if category in _MEALS:
        return "Meals"
    return category


def _column(ws, column: int) -> list[str]:
    """Values from row 2 downward: stripped, empty cells skipped, repeats dropped, sheet order kept."""
    seen: dict[str, None] = {}
    for (value,) in ws.iter_rows(min_row=2, min_col=column, max_col=column, values_only=True):
        text = "" if value is None else str(value).strip()
        if text:
            seen.setdefault(text, None)
    return list(seen)


@functools.lru_cache(maxsize=1)
def template_lists() -> dict:
    """Clients (Lists!D), projects (Lists!E) and Expenses!C68, read once per process.

    The workbook is opened read-only and closed after the read; it is never written.
    """
    wb = load_workbook(TEMPLATE_PATH, read_only=True, data_only=True)
    try:
        ws = wb["Lists"]
        cell = next(wb["Expenses"].iter_rows(min_row=68, max_row=68, min_col=3, max_col=3, values_only=True), (None,))[0]
        return {
            "clients": _column(ws, 4),
            "projects": _column(ws, 5),
            "validated_by": "" if cell is None else str(cell).strip(),
        }
    finally:
        wb.close()
