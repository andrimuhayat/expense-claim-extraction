"""The claim writer, part A: claim validation, the data sheets, the rate table and the column widths."""
from datetime import date

import pytest

import lists
from xlsx_writer import Claim, ClaimHeader, InvalidClaim


def claim(**over):
    fields = dict(employee_name="Alex Tan", office="ID", receipt_date=date(2026, 9, 30), description="Transport",
                  actual_currency="MYR", amount_actual=55.0, category="Taxi")
    return Claim(**{**fields, **over})


def test_category_outside_the_template_list_is_refused():
    with pytest.raises(InvalidClaim) as error:
        claim(category="Not A Real Category")
    assert isinstance(error.value, ValueError)
    assert str(error.value) == f"'Not A Real Category' is not one of the template's fixed categories: {lists.CATEGORIES}"


def test_chargeable_outside_the_template_list_is_refused():
    with pytest.raises(InvalidClaim) as error:
        claim(chargeable="Maybe")
    assert str(error.value) == f"'Maybe' is not one of the template's fixed Chargeable? values: {lists.CHARGEABLE_OPTIONS}"


@pytest.mark.parametrize("month", [0, 13])
def test_claim_month_outside_1_to_12_is_refused(month):
    with pytest.raises(InvalidClaim) as error:
        ClaimHeader("Alex Tan", "ID", 2026, month)
    assert str(error.value) == f"claim month must be 1-12, got {month}"


@pytest.mark.parametrize("value", lists.CHARGEABLE_OPTIONS + [None, ""])
def test_each_chargeable_option_and_a_blank_value_are_accepted(value):
    assert claim(chargeable=value).chargeable == value


def test_header_normalizes_currencies_and_defaults_payout_to_the_office_currency():
    def currencies(header):
        return header.target_currency, header.payout_currency

    assert currencies(ClaimHeader("Alex Tan", "ID", 2026, 9)) == ("SGD", "IDR")
    assert ClaimHeader("Alex Tan", "ID", 2026, 9, target_currency=" sgd ").target_currency == "SGD"
    assert ClaimHeader("Alex Tan", "ID", 2026, 9, payout_currency="rm").payout_currency == "MYR"
    assert ClaimHeader("Alex Tan", "MY", 2026, 9).payout_currency == "MYR"
    assert ClaimHeader("Alex Tan", "XX", 2026, 9).payout_currency == "SGD"
    assert ClaimHeader("Alex Tan", "ID", 2026, 9, payout_currency="").payout_currency == "IDR"


def test_header_from_first_claim_takes_employee_office_target_and_receipt_month():
    header = ClaimHeader.from_first_claim(claim(receipt_date=date(2026, 10, 2)))
    assert (header.employee_name, header.office, header.claim_year, header.claim_month,
            header.target_currency, header.payout_currency) == ("Alex Tan", "ID", 2026, 10, "SGD", "IDR")
