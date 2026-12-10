"""The claim form's dropdown lists: the one source for the page, the prompt and the Excel writer.

The fixed lists mirror template/expense-claim-template.xlsx. Tests compare them with the
template, so a template change that is not copied here fails `make test`.
"""
from __future__ import annotations

from pathlib import Path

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
