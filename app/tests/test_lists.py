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
