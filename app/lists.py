"""The claim form's dropdown lists: the one source for the page, the prompt and the Excel writer.

The fixed lists mirror template/expense-claim-template.xlsx. Tests compare them with the
template, so a template change that is not copied here fails `make test`.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "template" / "expense-claim-template.xlsx"

# Lists!B2:B30. Template cell B29 reads "Stationery " with a trailing space; this list has none.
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

_GROUPED_DESCRIPTIONS = {
    "Taxi": "Transport", "Transportation fee": "Transport", "Travel": "Transport",
    "Meal": "Meals", "Food": "Meals", "Coffee": "Meals",
}


def description_for(category: str) -> str:
    """The claim description (column C) of a category (column H). The match is exact."""
    return _GROUPED_DESCRIPTIONS.get(category, category)


@dataclass(frozen=True)
class TemplateLists:
    """The values an office sets in its copy of the template."""

    clients: tuple[str, ...]
    projects: tuple[str, ...]
    validated_by: str


def _text(value: object) -> str:
    return "" if value is None else str(value).strip()


def _names(values: list[object]) -> tuple[str, ...]:
    """Stripped, without empty cells and duplicates, in sheet order."""
    return tuple(dict.fromkeys(name for name in map(_text, values) if name))


@functools.cache
def read_template_lists(path: Path = TEMPLATE_PATH) -> TemplateLists:
    """Clients (Lists column D), projects (column E) and Validated-by (Expenses!C68).

    The workbook is opened read-only and read once per process. A read that raises is not cached.
    """
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = list(wb["Lists"].iter_rows(min_row=2, min_col=4, max_col=5, values_only=True))
        return TemplateLists(
            clients=_names([row[0] for row in rows]),
            projects=_names([row[1] for row in rows]),
            validated_by=_text(wb["Expenses"]["C68"].value),
        )
    finally:
        wb.close()
