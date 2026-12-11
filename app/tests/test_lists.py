import hashlib

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

import lists
import main

client = TestClient(main.app, base_url="http://127.0.0.1")


def _template_column(sheet, column, first_row, last_row):
    wb = load_workbook(lists.TEMPLATE_PATH, read_only=True)
    try:
        return [row[0] for row in wb[sheet].iter_rows(
            min_row=first_row, max_row=last_row, min_col=column, max_col=column, values_only=True)]
    finally:
        wb.close()


def test_categories_mirror_the_template_list_without_trailing_spaces():
    template = [str(v).strip() for v in _template_column("Lists", 2, 2, 30)]
    assert template == lists.CATEGORIES
    assert len(lists.CATEGORIES) == 29
    assert lists.CATEGORIES[0] == "Supplies"
    assert lists.CATEGORIES[13] == "Meal"
    assert lists.CATEGORIES[27] == "Stationery"
    assert lists.CATEGORIES[28] == "Office equipment"
    assert all(c == c.strip() for c in lists.CATEGORIES)


def test_chargeable_options_equal_the_template_validation_of_l12():
    wb = load_workbook(lists.TEMPLATE_PATH)
    try:
        dvs = [dv for dv in wb["Expenses"].data_validations.dataValidation if "L12" in dv.sqref]
    finally:
        wb.close()
    assert len(dvs) == 1
    assert dvs[0].formula1.strip('"').split(",") == lists.CHARGEABLE_OPTIONS
    assert lists.CHARGEABLE_OPTIONS == ["Yes to client", "Yes to other entity", "No"]


def test_countries_of_booking_are_the_fifteen_in_order():
    assert lists.COUNTRIES_OF_BOOKING == [
        "United States", "Indonesia", "Malaysia", "Singapore", "Vietnam",
        "Thailand", "Philippines", "India", "Japan", "China", "Hong Kong",
        "Australia", "United Kingdom", "France", "Germany",
    ]


def test_office_currency_maps_each_office_to_its_currency():
    assert lists.OFFICE_CURRENCY == {"ID": "IDR", "MY": "MYR", "SG": "SGD"}


@pytest.mark.parametrize("category, description", [
    ("Taxi", "Transport"), ("Transportation fee", "Transport"), ("Travel", "Transport"),
    ("Meal", "Meals"), ("Food", "Meals"), ("Coffee", "Meals"),
    ("Hotel", "Hotel"), ("Software", "Software"),
])
def test_description_groups_transport_and_meals(category, description):
    assert lists.description_for(category) == description


def test_categories_endpoint_returns_the_29_values():
    response = client.get("/api/categories")
    assert response.status_code == 200
    body = response.json()
    assert body == lists.CATEGORIES
    assert (body[0], body[13], body[27], body[28]) == ("Supplies", "Meal", "Stationery", "Office equipment")
    assert len(body[27]) == 10


def test_countries_and_chargeable_endpoints_return_their_lists():
    countries = client.get("/api/countries")
    chargeable = client.get("/api/chargeable-options")
    assert countries.status_code == 200
    assert countries.json() == lists.COUNTRIES_OF_BOOKING
    assert chargeable.status_code == 200
    assert chargeable.json() == lists.CHARGEABLE_OPTIONS


def test_lists_endpoint_returns_office_currency_and_descriptions():
    response = client.get("/api/lists")
    assert response.status_code == 200
    body = response.json()
    assert body["office_currency"] == {"ID": "IDR", "MY": "MYR", "SG": "SGD"}
    assert list(body["descriptions"]) == lists.CATEGORIES
    assert body["descriptions"]["Taxi"] == "Transport"
    assert body["descriptions"]["Coffee"] == "Meals"
    assert body["descriptions"]["Hotel"] == "Hotel"
    assert body["descriptions"]["Software"] == "Software"


def test_clients_and_projects_come_from_the_template():
    first_client = str(_template_column("Lists", 4, 2, 2)[0]).strip()
    first_project = str(_template_column("Lists", 5, 2, 2)[0]).strip()
    body = client.get("/api/lists").json()
    assert first_client in body["clients"]
    assert first_project in body["projects"]
    assert len(set(body["clients"])) == len(body["clients"])
    assert len(set(body["projects"])) == len(body["projects"])
    assert body["validated_by"] == ""


@pytest.fixture
def fresh_cache():
    lists.template_lists.cache_clear()
    yield
    lists.template_lists.cache_clear()


def test_lists_skip_blank_cells_and_drop_repeats_in_sheet_order(monkeypatch, tmp_path, fresh_cache):
    wb = Workbook()
    wb.active.title = "Expenses"
    wb["Expenses"]["C68"] = " Lead "
    sheet = wb.create_sheet("Lists")
    for row, value in enumerate([" Acme ", None, "   ", "Acme", 42], start=2):
        sheet.cell(row=row, column=4, value=value)
    sheet["E2"] = "P1"
    path = tmp_path / "template.xlsx"
    wb.save(path)
    monkeypatch.setattr(lists, "TEMPLATE_PATH", path)

    assert lists.template_lists() == {"clients": ["Acme", "42"], "projects": ["P1"], "validated_by": "Lead"}


def test_template_is_read_once_and_never_written(fresh_cache):
    before = (hashlib.sha256(lists.TEMPLATE_PATH.read_bytes()).hexdigest(), lists.TEMPLATE_PATH.stat().st_mtime_ns)
    first = lists.template_lists()
    assert lists.template_lists() is first
    assert client.get("/api/lists").status_code == 200
    after = (hashlib.sha256(lists.TEMPLATE_PATH.read_bytes()).hexdigest(), lists.TEMPLATE_PATH.stat().st_mtime_ns)
    assert after == before
