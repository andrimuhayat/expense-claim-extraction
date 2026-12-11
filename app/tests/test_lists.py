from openpyxl import load_workbook

import lists


def _template_values(sheet, cell_range):
    wb = load_workbook(lists.TEMPLATE_PATH, read_only=True, data_only=True)
    try:
        return [row[0].value for row in wb[sheet][cell_range]]
    finally:
        wb.close()


def _validation_list(sheet, cell):
    wb = load_workbook(lists.TEMPLATE_PATH)
    for dv in wb[sheet].data_validations.dataValidation:
        if cell in str(dv.sqref):
            return dv.formula1.strip('"').split(",")
    raise AssertionError(f"no validation on {cell}")


def test_categories_mirror_the_template_list_without_trailing_spaces():
    expected = [c.strip() for c in _template_values("Lists", "B2:B30")]
    assert lists.CATEGORIES == expected
    assert len(lists.CATEGORIES) == 29
    assert lists.CATEGORIES[0] == "Supplies"
    assert lists.CATEGORIES[13] == "Meal"
    assert lists.CATEGORIES[27] == "Stationery"
    assert len(lists.CATEGORIES[27]) == 10
    assert lists.CATEGORIES[28] == "Office equipment"
    assert all(c == c.strip() for c in lists.CATEGORIES)


def test_chargeable_options_equal_the_template_validation():
    assert _validation_list("Expenses", "L12") == lists.CHARGEABLE_OPTIONS
    assert lists.CHARGEABLE_OPTIONS == ["Yes to client", "Yes to other entity", "No"]


def test_countries_equal_the_template_validation():
    assert _validation_list("Expenses", "D12") == lists.COUNTRIES_OF_BOOKING
    assert len(lists.COUNTRIES_OF_BOOKING) == 15
    assert lists.COUNTRIES_OF_BOOKING[:5] == ["United States", "Indonesia", "Malaysia", "Singapore", "Vietnam"]
    assert lists.COUNTRIES_OF_BOOKING[-1] == "Germany"


def test_description_for_groups_transport_and_meals():
    for category in ("Taxi", "Transportation fee", "Travel"):
        assert lists.description_for(category) == "Transport"
    for category in ("Meal", "Food", "Coffee"):
        assert lists.description_for(category) == "Meals"
    assert lists.description_for("Hotel") == "Hotel"
    assert lists.description_for("Software") == "Software"
    assert lists.description_for("Stationery") == "Stationery"


def test_template_lists_read_clients_and_projects_from_the_sheet():
    first_client = _template_values("Lists", "D2:D2")[0]
    first_project = _template_values("Lists", "E2:E2")[0]
    found = lists.template_lists()
    assert str(first_client).strip() in found.clients
    assert str(first_project).strip() in found.projects
    assert len(set(found.clients)) == len(found.clients)
    assert len(set(found.projects)) == len(found.projects)


def test_validated_by_is_empty_when_c68_is_empty():
    assert lists.template_lists().validated_by == ""


def test_template_is_read_once_and_never_changed():
    import hashlib

    def digest():
        return hashlib.sha256(lists.TEMPLATE_PATH.read_bytes()).hexdigest()

    before = digest()
    lists.template_lists.cache_clear()
    assert lists.template_lists() is lists.template_lists()
    assert digest() == before


from fastapi.testclient import TestClient

import main

client = TestClient(main.app, base_url="http://127.0.0.1")


def test_categories_endpoint_returns_the_29_values():
    response = client.get("/api/categories")
    assert response.status_code == 200
    assert response.json() == lists.CATEGORIES


def test_countries_and_chargeable_endpoints_keep_the_order():
    assert client.get("/api/countries").json() == lists.COUNTRIES_OF_BOOKING
    assert client.get("/api/chargeable-options").json() == lists.CHARGEABLE_OPTIONS


def test_lists_endpoint_returns_currencies_and_descriptions():
    body = client.get("/api/lists").json()
    assert body["office_currency"] == {"ID": "IDR", "MY": "MYR", "SG": "SGD"}
    assert list(body["descriptions"]) == client.get("/api/categories").json()
    assert body["descriptions"]["Taxi"] == "Transport"
    assert body["descriptions"]["Coffee"] == "Meals"
    assert body["descriptions"]["Hotel"] == "Hotel"
    assert body["descriptions"]["Software"] == "Software"


def test_lists_endpoint_returns_template_clients_and_projects():
    body = client.get("/api/lists").json()
    found = lists.template_lists()
    assert body["clients"] == list(found.clients)
    assert body["projects"] == list(found.projects)
    assert body["validated_by"] == found.validated_by
