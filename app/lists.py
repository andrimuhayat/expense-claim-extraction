"""The claim template's dropdown lists: one source for the page, the parser and the writer.

The fixed lists mirror template/expense-claim-template.xlsx. Clients, projects and the
validator name are read from the template once per process. The template is never written.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import openpyxl

TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "template" / "expense-claim-template.xlsx"

# Lists!B2:B30. The template's B29 reads "Stationery " with a trailing space.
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

_DESCRIPTION_GROUPS = {
    "Taxi": "Transport", "Transportation fee": "Transport", "Travel": "Transport",
    "Meal": "Meals", "Food": "Meals", "Coffee": "Meals",
}


def description_for(category: str) -> str:
    """The claim's coarse expense type (column C) for a category (column H)."""
    return _DESCRIPTION_GROUPS.get(category, category)


def unique_values(values) -> list[str]:
    """Stripped text values, empty cells skipped, duplicates dropped, order kept."""
    seen: list[str] = []
    for value in values:
        text = str(value).strip() if value is not None else ""
        if text and text not in seen:
            seen.append(text)
    return seen


@lru_cache(maxsize=1)
def template_lists() -> dict:
    """Clients, projects and the validator from the template, read once per process."""
    workbook = openpyxl.load_workbook(TEMPLATE_PATH, read_only=True)
    try:
        sheet = workbook["Lists"]
        clients = unique_values(row[0] for row in sheet.iter_rows(min_row=2, min_col=4, max_col=4, values_only=True))
        projects = unique_values(row[0] for row in sheet.iter_rows(min_row=2, min_col=5, max_col=5, values_only=True))
        validated_by = workbook["Expenses"]["C68"].value
    finally:
        workbook.close()
    return {
        "clients": clients,
        "projects": projects,
        "validated_by": str(validated_by).strip() if validated_by is not None else "",
    }


def all_lists() -> dict:
    """The body of GET /api/lists."""
    cached = template_lists()
    return {
        "clients": list(cached["clients"]),
        "projects": list(cached["projects"]),
        "validated_by": cached["validated_by"],
        "office_currency": dict(OFFICE_CURRENCY),
        "descriptions": {category: description_for(category) for category in CATEGORIES},
    }
