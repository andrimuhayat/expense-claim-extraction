"""The claim form's dropdown lists: the constants, the template reader and the four routes."""
import dataclasses
import hashlib

import openpyxl
import pytest

import lists

TEMPLATE_SHA256 = hashlib.sha256(lists.TEMPLATE_PATH.read_bytes()).hexdigest()


@pytest.fixture(autouse=True)
def _fresh_template_cache():
    lists.read_template_lists.cache_clear()
    yield
    lists.read_template_lists.cache_clear()


@pytest.fixture(scope="module")
def template_book():
    """The real template, opened writable because read-only mode loads no data validations. Never saved."""
    book = openpyxl.load_workbook(lists.TEMPLATE_PATH)
    yield book
    book.close()


@pytest.fixture
def load_spy(monkeypatch):
    """Records each workbook the module opens: how it was opened and whether it was closed."""
    calls, real = [], lists.load_workbook

    def spy(*args, **kwargs):
        wb = real(*args, **kwargs)
        call = {"read_only": kwargs.get("read_only"), "closed": False}
        calls.append(call)
        real_close = wb.close

        def close():
            call["closed"] = True
            real_close()

        wb.close = close
        return wb

    monkeypatch.setattr(lists, "load_workbook", spy)
    return calls


def _workbook(path, clients, projects, validated_by=None):
    """Saves a synthetic workbook shaped like the template: Expenses!C68 and Lists columns D and E."""
    book = openpyxl.Workbook()
    expenses = book.active
    expenses.title = "Expenses"
    expenses["C68"] = validated_by
    sheet = book.create_sheet("Lists")
    sheet["D1"], sheet["E1"] = "Client", "Project"
    for column, values in (("D", clients), ("E", projects)):
        for row, value in enumerate(values, start=2):
            if value is not None:
                sheet[f"{column}{row}"] = value
    book.save(path)
    book.close()
    return path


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


def test_template_lists_are_stripped_deduplicated_and_keep_sheet_order(tmp_path):
    path = _workbook(tmp_path / "lists.xlsx",
                     clients=["  Client A ", None, "Client B", "Client A", "   ", 1001, "Client C"],
                     projects=["Project X", "Project X", None, None, None, None, None, None, " Project Y "],
                     validated_by="  Reviewer One  ")
    result = lists.read_template_lists(path)
    assert result.clients == ("Client A", "Client B", "1001", "Client C")
    assert result.projects == ("Project X", "Project Y")
    assert result.validated_by == "Reviewer One"


@pytest.mark.parametrize("cell", [None, "   "])
def test_validated_by_is_empty_when_expenses_c68_is_blank(tmp_path, cell):
    path = _workbook(tmp_path / "blank.xlsx", ["Client A"], ["Project X"], validated_by=cell)
    assert lists.read_template_lists(path).validated_by == ""


def test_template_is_opened_read_only_once_closed_and_left_unchanged(load_spy):
    first = lists.read_template_lists()
    assert lists.read_template_lists() is first
    assert load_spy == [{"read_only": True, "closed": True}]
    assert hashlib.sha256(lists.TEMPLATE_PATH.read_bytes()).hexdigest() == TEMPLATE_SHA256


def test_template_lists_are_frozen_tuples():
    result = lists.read_template_lists()
    assert isinstance(result.clients, tuple) and isinstance(result.projects, tuple)
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.clients = ()


def test_a_failed_read_is_not_cached(tmp_path):
    path = tmp_path / "later.xlsx"
    with pytest.raises(FileNotFoundError):
        lists.read_template_lists(path)
    _workbook(path, ["Client A"], ["Project X"])
    assert lists.read_template_lists(path).clients == ("Client A",)
