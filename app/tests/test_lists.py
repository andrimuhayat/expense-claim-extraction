import hashlib

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

import lists
import main

# Taken at collection, before any test runs.
TEMPLATE_SHA256 = hashlib.sha256(lists.TEMPLATE_PATH.read_bytes()).hexdigest()
client = TestClient(main.app, base_url="http://127.0.0.1")


@pytest.fixture
def fresh_cache():
    lists.template_lists.cache_clear()
    yield
    lists.template_lists.cache_clear()


def read_cells(sheet, *coords):
    wb = load_workbook(lists.TEMPLATE_PATH, read_only=True, data_only=True)
    try:
        return [wb[sheet][c].value for c in coords]
    finally:
        wb.close()


def test_categories_mirror_the_lists_sheet_without_trailing_spaces():
    cells = read_cells("Lists", *[f"B{row}" for row in range(2, 31)])
    assert lists.CATEGORIES == [c.strip() for c in cells]
    assert len(lists.CATEGORIES) == 29
    assert all(c == c.strip() for c in lists.CATEGORIES)
    assert lists.CATEGORIES[27] == "Stationery"


def test_countries_and_chargeable_options_equal_the_expenses_validations():
    wb = load_workbook(lists.TEMPLATE_PATH)  # full mode: read-only skips data validations; never saved
    try:
        validations = wb["Expenses"].data_validations.dataValidation
    finally:
        wb.close()
    by_cell = {cell: dv for dv in validations for cell in ("D12", "L12") if cell in dv.sqref}
    assert by_cell["D12"].formula1.strip('"').split(",") == lists.COUNTRIES_OF_BOOKING
    assert by_cell["L12"].formula1.strip('"').split(",") == lists.CHARGEABLE_OPTIONS
    assert lists.CHARGEABLE_OPTIONS == ["Yes to client", "Yes to other entity", "No"]


@pytest.mark.parametrize("category, description", [
    ("Taxi", "Transport"), ("Transportation fee", "Transport"), ("Travel", "Transport"),
    ("Meal", "Meals"), ("Food", "Meals"), ("Coffee", "Meals"),
    ("Hotel", "Hotel"), ("Software", "Software"),
])
def test_description_for_groups_transport_and_meals(category, description):
    assert lists.description_for(category) == description


def test_office_currency_maps_each_office():
    assert lists.OFFICE_CURRENCY == {"ID": "IDR", "MY": "MYR", "SG": "SGD"}


def test_template_lists_strip_skip_blanks_and_drop_duplicates_in_sheet_order(tmp_path, monkeypatch, fresh_cache):
    wb = Workbook()
    sheet = wb.active
    sheet.title = "Lists"
    for row, value in enumerate([" Client X ", None, "Client X", "Client Y"], start=2):
        sheet.cell(row, 4, value)
    for row, value in enumerate(["Project Q", "  ", "Project R"], start=2):
        sheet.cell(row, 5, value)
    wb.create_sheet("Expenses")["C68"] = "Finance Lead"
    path = tmp_path / "template.xlsx"
    wb.save(path)
    monkeypatch.setattr(lists, "TEMPLATE_PATH", path)

    assert lists.template_lists() == lists.TemplateLists(
        ("Client X", "Client Y"), ("Project Q", "Project R"), "Finance Lead")


def test_template_lists_reads_the_template_placeholders(fresh_cache):
    d2, e2 = read_cells("Lists", "D2", "E2")
    (c68,) = read_cells("Expenses", "C68")
    got = lists.template_lists()
    assert got.clients[0] == d2.strip()
    assert got.projects[0] == e2.strip()
    assert got.validated_by == (c68 or "")


def test_template_is_opened_once_and_read_only(monkeypatch, fresh_cache):
    opened = []
    real = lists.load_workbook

    def spy(path, **kwargs):
        opened.append(kwargs)
        return real(path, **kwargs)

    monkeypatch.setattr(lists, "load_workbook", spy)
    lists.template_lists()
    lists.template_lists()
    assert opened == [{"read_only": True, "data_only": True}]


def test_categories_route_returns_the_29_template_categories():
    response = client.get("/api/categories")
    assert response.status_code == 200
    body = response.json()
    assert body == lists.CATEGORIES and len(body) == 29
    assert (body[0], body[13], body[27], body[28]) == ("Supplies", "Meal", "Stationery", "Office equipment")
    assert len(body[27]) == 10


def test_countries_and_chargeable_routes_keep_the_ticket_order():
    assert client.get("/api/countries").json() == [
        "United States", "Indonesia", "Malaysia", "Singapore", "Vietnam", "Thailand", "Philippines", "India",
        "Japan", "China", "Hong Kong", "Australia", "United Kingdom", "France", "Germany"]
    assert client.get("/api/chargeable-options").json() == ["Yes to client", "Yes to other entity", "No"]


def test_lists_route_serves_office_currency_and_one_description_per_category():
    body = client.get("/api/lists").json()
    assert body["office_currency"] == {"ID": "IDR", "MY": "MYR", "SG": "SGD"}
    assert list(body["descriptions"]) == client.get("/api/categories").json()
    d = body["descriptions"]
    assert (d["Taxi"], d["Coffee"], d["Hotel"], d["Software"]) == ("Transport", "Meals", "Hotel", "Software")


def test_lists_route_serves_clients_and_projects_from_the_template(fresh_cache):
    d2, e2 = read_cells("Lists", "D2", "E2")
    body = client.get("/api/lists").json()
    for key, placeholder in (("clients", d2), ("projects", e2)):
        assert placeholder.strip() in body[key]
        assert len(body[key]) == len(set(body[key]))
    assert isinstance(body["validated_by"], str)


def test_the_template_bytes_are_unchanged_after_the_reads(fresh_cache):  # keep last in the file
    client.get("/api/lists")
    assert hashlib.sha256(lists.TEMPLATE_PATH.read_bytes()).hexdigest() == TEMPLATE_SHA256
