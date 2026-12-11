"""The template's dropdown lists, in one place.

The constants mirror template/expense-claim-template.xlsx. Later tickets validate
claim rows against them.
"""
from __future__ import annotations

from pathlib import Path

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
