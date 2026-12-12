"""The claim template's dropdown values: one source for extraction, the review table and the Excel writer."""
from __future__ import annotations

import functools
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "template" / "expense-claim-template.xlsx"

# Lists!B2:B30 of the template; its B29 reads "Stationery " with a trailing space.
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

_DESCRIPTIONS = {
    "Taxi": "Transport", "Transportation fee": "Transport", "Travel": "Transport",
    "Meal": "Meals", "Food": "Meals", "Coffee": "Meals",
}


def description_for(category: str) -> str:
    """The claim description (column C) that follows from a category (column H)."""
    return _DESCRIPTIONS.get(category, category)


@dataclass(frozen=True)
class TemplateLists:
    clients: tuple[str, ...]
    projects: tuple[str, ...]
    validated_by: str


@functools.cache
def template_lists() -> TemplateLists:
    """Lists!D and Lists!E from row 2 down, and Expenses!C68; read once per process, never written."""
    wb = load_workbook(TEMPLATE_PATH, read_only=True, data_only=True)
    try:
        rows = list(wb["Lists"].iter_rows(min_row=2, min_col=4, max_col=5, values_only=True))
        validated_by = wb["Expenses"]["C68"].value
    finally:
        wb.close()
    return TemplateLists(_names(row[0] for row in rows), _names(row[1] for row in rows),
                         "" if validated_by is None else str(validated_by))


def _names(values) -> tuple[str, ...]:
    """Stripped, blanks skipped, duplicates dropped, sheet order kept."""
    return tuple(dict.fromkeys(name for value in values if value is not None and (name := str(value).strip())))
