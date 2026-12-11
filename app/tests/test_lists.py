"""Part A of RCP-1: the template's dropdown lists, served from one source."""
import hashlib
from pathlib import Path

import openpyxl
from fastapi.testclient import TestClient

import lists
import main

client = TestClient(main.app, base_url="http://127.0.0.1")
TEMPLATE = Path(__file__).resolve().parents[2] / "template" / "expense-claim-template.xlsx"


def _template_sha() -> str:
    return hashlib.sha256(TEMPLATE.read_bytes()).hexdigest()


def test_categories_endpoint_returns_the_29_template_categories_in_order():
    response = client.get("/api/categories")
    assert response.status_code == 200
    body = response.json()
    assert body == lists.CATEGORIES
    assert len(body) == 29
    assert body[0] == "Supplies"
    assert body[13] == "Meal"
    assert body[27] == "Stationery"
    assert len(body[27]) == 10
    assert body[28] == "Office equipment"


def test_categories_match_the_template_lists_column_without_stray_spaces():
    workbook = openpyxl.load_workbook(TEMPLATE, read_only=True)
    try:
        cells = [row[0] for row in workbook["Lists"].iter_rows(min_row=2, max_row=30, min_col=2, max_col=2,
                                                                values_only=True)]
    finally:
        workbook.close()
    assert lists.CATEGORIES == [c.strip() for c in cells]
    assert all(c == c.strip() for c in lists.CATEGORIES)


def test_countries_endpoint_returns_the_15_countries_in_order():
    response = client.get("/api/countries")
    assert response.status_code == 200
    assert response.json() == [
        "United States", "Indonesia", "Malaysia", "Singapore", "Vietnam",
        "Thailand", "Philippines", "India", "Japan", "China", "Hong Kong",
        "Australia", "United Kingdom", "France", "Germany",
    ]


def test_chargeable_options_endpoint_returns_the_3_options_in_order():
    response = client.get("/api/chargeable-options")
    assert response.status_code == 200
    assert response.json() == ["Yes to client", "Yes to other entity", "No"]


def test_chargeable_options_equal_the_template_validation_list():
    workbook = openpyxl.load_workbook(TEMPLATE)
    validations = {str(dv.sqref): dv.formula1 for dv in workbook["Expenses"].data_validations.dataValidation}
    assert lists.CHARGEABLE_OPTIONS == validations["L12:L65"].strip('"').split(",")


def test_countries_equal_the_template_validation_list():
    workbook = openpyxl.load_workbook(TEMPLATE)
    validations = {str(dv.sqref): dv.formula1 for dv in workbook["Expenses"].data_validations.dataValidation}
    assert lists.COUNTRIES_OF_BOOKING == validations["D12:D65"].strip('"').split(",")


def test_lists_returns_the_office_currencies():
    body = client.get("/api/lists").json()
    assert body["office_currency"] == {"ID": "IDR", "MY": "MYR", "SG": "SGD"}


def test_lists_returns_one_description_per_category():
    descriptions = client.get("/api/lists").json()["descriptions"]
    assert list(descriptions) == client.get("/api/categories").json()
    assert descriptions["Taxi"] == "Transport"
    assert descriptions["Coffee"] == "Meals"
    assert descriptions["Hotel"] == "Hotel"
    assert descriptions["Software"] == "Software"


def test_description_groups_transport_and_meals_and_keeps_other_categories():
    assert [lists.description_for(c) for c in ("Taxi", "Transportation fee", "Travel")] == ["Transport"] * 3
    assert [lists.description_for(c) for c in ("Meal", "Food", "Coffee")] == ["Meals"] * 3
    assert lists.description_for("Flight") == "Flight"


def test_lists_returns_clients_and_projects_read_from_the_template():
    workbook = openpyxl.load_workbook(TEMPLATE, read_only=True)
    try:
        first_client = workbook["Lists"]["D2"].value.strip()
        first_project = workbook["Lists"]["E2"].value.strip()
    finally:
        workbook.close()
    body = client.get("/api/lists").json()
    assert first_client in body["clients"]
    assert first_project in body["projects"]
    assert len(body["clients"]) == len(set(body["clients"]))
    assert len(body["projects"]) == len(set(body["projects"]))


def test_lists_returns_validated_by_as_empty_text_for_an_empty_cell():
    assert client.get("/api/lists").json()["validated_by"] == ""


def test_column_reader_strips_skips_empty_cells_and_drops_duplicates():
    assert lists.unique_values([" Client A ", None, "", "Client B", "Client A", "  "]) == ["Client A", "Client B"]


def test_template_lists_are_read_once_per_process(monkeypatch):
    lists.template_lists.cache_clear()
    opened = []
    real_load = lists.openpyxl.load_workbook

    def counting_load(*args, **kwargs):
        opened.append(kwargs.get("read_only"))
        return real_load(*args, **kwargs)

    monkeypatch.setattr(lists.openpyxl, "load_workbook", counting_load)
    client.get("/api/lists")
    client.get("/api/lists")
    assert opened == [True]


def test_reading_the_lists_leaves_the_template_bytes_unchanged():
    before = _template_sha()
    lists.template_lists.cache_clear()
    client.get("/api/lists")
    assert _template_sha() == before
