"""The template's dropdown lists, in one place.

The constants mirror template/expense-claim-template.xlsx. Later tickets validate
claim rows against them.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "template" / "expense-claim-template.xlsx"

CATEGORIES = [
    "Supplies", "Staff Entertainment", "Travel", "Postage", "Receptions",
    "Marketing", "Training", "Telecom", "Software", "Hotel",
    "Printing & Stationery", "Insurance", "Fixed Assets", "Meal",
    "Transportation fee", "Food", "Taxi", "Travel insurance", "E-sim",
    "Flight", "Laptop", "Laptop delivery", "Phone", "Headset",
    "Laptop insurance", "Gift", "Coffee", "Stationery", "Office equipment",
]

COUNTRIES_OF_BOOKING = [
    "United States", "Indonesia", "Malaysia", "Singapore", "Vietnam",
    "Thailand", "Philippines", "India", "Japan", "China", "Hong Kong",
    "Australia", "United Kingdom", "France", "Germany",
]

CHARGEABLE_OPTIONS = ["Yes to client", "Yes to other entity", "No"]

OFFICE_CURRENCY = {"ID": "IDR", "MY": "MYR", "SG": "SGD"}

_TRANSPORT = {"Taxi", "Transportation fee", "Travel"}
_MEALS = {"Meal", "Food", "Coffee"}


def description_for(category: str) -> str:
    """The claim description (column C) that follows from a category (column H)."""
    if category in _TRANSPORT:
        return "Transport"
    if category in _MEALS:
        return "Meals"
    return category


@dataclass(frozen=True)
class TemplateLists:
    clients: tuple[str, ...]
    projects: tuple[str, ...]
    validated_by: str


def _column(sheet, column: str) -> tuple[str, ...]:
    """Stripped values from row 2 down: empty cells skipped, duplicates dropped, order kept."""
    seen: dict[str, None] = {}
    for row in sheet.iter_rows(min_row=2, min_col=_col_index(column), max_col=_col_index(column)):
        value = row[0].value
        text = str(value).strip() if value is not None else ""
        if text:
            seen.setdefault(text, None)
    return tuple(seen)


def _col_index(column: str) -> int:
    return ord(column.upper()) - ord("A") + 1


@functools.cache
def template_lists() -> TemplateLists:
    """Clients and projects from the Lists sheet, read once per process. The template is never written."""
    wb = load_workbook(TEMPLATE_PATH, read_only=True, data_only=True)
    try:
        lists_sheet = wb["Lists"]
        validated = wb["Expenses"]["C68"].value
        return TemplateLists(
            clients=_column(lists_sheet, "D"),
            projects=_column(lists_sheet, "E"),
            validated_by=str(validated).strip() if validated is not None else "",
        )
    finally:
        wb.close()
