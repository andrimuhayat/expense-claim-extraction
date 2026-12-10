"""The claim form's dropdown lists: the constants, the template reader and the four routes."""
import openpyxl
import pytest

import lists


@pytest.fixture(scope="module")
def template_book():
    """The real template, opened writable because read-only mode loads no data validations. Never saved."""
    book = openpyxl.load_workbook(lists.TEMPLATE_PATH)
    yield book
    book.close()


def _validation_list(book, cell):
    dv = next(dv for dv in book["Expenses"].data_validations.dataValidation if cell in dv.sqref)
    return dv.formula1.strip('"').split(",")


def test_categories_match_lists_b2_to_b30_of_the_template(template_book):
    ws = template_book["Lists"]
    assert [ws[f"B{r}"].value.strip() for r in range(2, 31)] == lists.CATEGORIES
    assert ws["B31"].value is None
    assert len(lists.CATEGORIES) == 29
    assert lists.CATEGORIES[0] == "Supplies" and lists.CATEGORIES[13] == "Meal"
    assert lists.CATEGORIES[27] == "Stationery" and len(lists.CATEGORIES[27]) == 10
    assert lists.CATEGORIES[28] == "Office equipment"
    assert all(c == c.strip() for c in lists.CATEGORIES)


def test_countries_match_the_validation_list_of_expenses_d12_to_d65(template_book):
    assert lists.COUNTRIES_OF_BOOKING == _validation_list(template_book, "D12")
    assert len(lists.COUNTRIES_OF_BOOKING) == 15
    assert lists.COUNTRIES_OF_BOOKING[0] == "United States" and lists.COUNTRIES_OF_BOOKING[-1] == "Germany"


def test_chargeable_options_match_the_validation_list_of_expenses_l12_to_l65(template_book):
    assert lists.CHARGEABLE_OPTIONS == ["Yes to client", "Yes to other entity", "No"]
    assert lists.CHARGEABLE_OPTIONS == _validation_list(template_book, "L12")


def test_office_currency_maps_each_office_to_its_currency():
    assert lists.OFFICE_CURRENCY == {"ID": "IDR", "MY": "MYR", "SG": "SGD"}


@pytest.mark.parametrize("category, description", [
    ("Taxi", "Transport"), ("Transportation fee", "Transport"), ("Travel", "Transport"),
    ("Meal", "Meals"), ("Food", "Meals"), ("Coffee", "Meals"),
    ("Hotel", "Hotel"), ("Software", "Software"),
    ("taxi", "taxi"), ("Stationery ", "Stationery "), ("", ""),
])
def test_description_for_groups_transport_and_meals_and_keeps_anything_else(category, description):
    assert lists.description_for(category) == description


def test_description_for_keeps_every_ungrouped_category():
    grouped = {"Taxi", "Transportation fee", "Travel", "Meal", "Food", "Coffee"}
    assert all(lists.description_for(c) == c for c in lists.CATEGORIES if c not in grouped)
