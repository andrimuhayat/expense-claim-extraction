"""The claim writer: types, the Expenses and Expenses_for_Glints sheets and the rate table."""
from datetime import date

import pytest

import lists
from xlsx_writer import Claim, ClaimHeader


def claim(**overrides) -> Claim:
    fields = dict(employee_name="Alex Tan", office="ID", receipt_date=date(2026, 9, 30), description="Transport",
                  actual_currency="MYR", amount_actual=55.0, category="Taxi")
    return Claim(**{**fields, **overrides})


def test_category_outside_template_list_is_refused():
    with pytest.raises(ValueError, match="'Not A Real Category' is not one of the template's fixed categories"):
        claim(category="Not A Real Category")


def test_chargeable_outside_template_list_is_refused_and_each_option_accepted():
    with pytest.raises(ValueError, match="'Maybe' is not one of the template's fixed Chargeable\\? values"):
        claim(chargeable="Maybe")
    for option in lists.CHARGEABLE_OPTIONS:
        assert claim(chargeable=option).chargeable == option


def test_claim_month_outside_1_to_12_is_refused():
    with pytest.raises(ValueError, match="claim month must be 1-12, got 13"):
        ClaimHeader("Alex Tan", "ID", 2026, 13)


def test_header_normalizes_currencies_and_defaults_payout_to_office():
    assert ClaimHeader("Alex Tan", "ID", 2026, 9).payout_currency == "IDR"
    assert ClaimHeader("A", "MY", 2026, 9, payout_currency=" rm ").payout_currency == "MYR"
    h = ClaimHeader.from_first_claim(claim(receipt_date=date(2026, 9, 30)))
    assert (h.employee_name, h.office, h.claim_year, h.claim_month, h.target_currency) == (
        "Alex Tan", "ID", 2026, 9, "SGD")
