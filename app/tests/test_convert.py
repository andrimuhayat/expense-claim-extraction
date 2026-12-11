import pytest

import bi_rates
import convert as conversion

SEPTEMBER = {"SGD": 14143.4, "MYR": 4436.59, "USD": 18087.99}


def stub(code, year, month):
    assert (year, month) == (2026, 9)
    return SEPTEMBER[code]


# claim_month

def test_claim_month_is_the_month_with_most_receipts():
    assert conversion.claim_month(["2026-09-30", "2026-09-12", "2026-10-02"]) == "2026-09"


def test_claim_month_tie_goes_to_the_later_month():
    assert conversion.claim_month(["2026-09-30", "2026-10-02"]) == "2026-10"


def test_claim_month_skips_empty_missing_and_malformed_dates():
    assert conversion.claim_month(["", None, "2026-1"]) == ""


def test_claim_month_of_48_september_and_6_october_receipts_is_september():
    dates = [f"2026-09-{day % 30 + 1:02d}" for day in range(48)] + [f"2026-10-0{day + 1}" for day in range(6)]
    assert conversion.claim_month(dates) == "2026-09"


# convert

def test_convert_myr_to_sgd_goes_through_idr():
    assert conversion.convert(100, "MYR", 2026, 9, rate_lookup=stub) == pytest.approx(100 / 3.187898814, rel=1e-9)
    assert conversion.convert(100, "MYR", 2026, 9, rate_lookup=stub) == pytest.approx(31.3686242, rel=1e-8)


def test_convert_rm_equals_myr():
    assert conversion.convert(100, "RM", 2026, 9, rate_lookup=stub) == \
        conversion.convert(100, "MYR", 2026, 9, rate_lookup=stub)


def test_convert_idr_source_needs_only_the_target_rate():
    looked_up = []

    def lookup(code, year, month):
        looked_up.append(code)
        return stub(code, year, month)

    assert conversion.convert(1_000_000, "idr", 2026, 9, rate_lookup=lookup) == pytest.approx(1_000_000 / 14143.4)
    assert conversion.convert(1_000_000, "IDR", 2026, 9, rate_lookup=lookup) == pytest.approx(70.7043568, rel=1e-8)
    assert looked_up == ["SGD", "SGD"]


def test_convert_usd_to_idr_target_needs_only_the_source_rate():
    assert conversion.convert(100, "USD", 2026, 9, target_currency="IDR", rate_lookup=stub) == \
        pytest.approx(1_808_799.0, rel=1e-12)


def test_convert_idr_to_idr_makes_no_lookup():
    def refuse(*args):
        raise AssertionError("no lookup expected")

    assert conversion.convert(5000, "IDR", 2026, 9, target_currency="idr", rate_lookup=refuse) == 5000


def test_convert_defaults_to_sgd_and_the_monthly_sell_rate():
    assert conversion.DEFAULT_TARGET_CURRENCY == "SGD"
    assert conversion.convert(14143.4, "IDR", 2026, 9) == pytest.approx(1.0)


def test_convert_rejects_inr():
    with pytest.raises(bi_rates.UnsupportedCurrency):
        conversion.convert(100, "INR", 2026, 9, rate_lookup=stub)


# code and rate_per_target

def test_code_strips_upper_cases_and_applies_aliases():
    assert conversion.code(" rm ") == "MYR"
    assert conversion.code("sgd") == "SGD"
    assert conversion.code(None) == ""


def test_rate_per_target_of_the_same_currency_is_one_without_a_lookup(monkeypatch):
    def refuse(*args):
        raise AssertionError("no lookup expected")

    monkeypatch.setattr(bi_rates, "monthly_sell_rate", refuse)
    assert conversion.rate_per_target("SGD", "SGD", 2026, 9) == 1.0
    assert conversion.rate_per_target("rm", "MYR", 2026, 9) == 1.0


def test_rate_per_target_of_idr_is_the_target_sell_rate():
    assert conversion.rate_per_target("IDR", "SGD", 2026, 9) == 14143.4


def test_rate_per_target_crosses_through_idr():
    assert conversion.rate_per_target("MYR", "SGD", 2026, 9) == pytest.approx(3.187898814, rel=1e-6)
    assert conversion.rate_per_target("USD", "SGD", 2026, 9) == pytest.approx(0.7819221483, rel=1e-6)


def test_rate_per_target_of_rm_equals_myr():
    assert conversion.rate_per_target("RM", "SGD", 2026, 9) == conversion.rate_per_target("MYR", "SGD", 2026, 9)


def test_rate_per_target_october_reference_figures():
    assert conversion.rate_per_target("IDR", "SGD", 2026, 10) == 14257.56
    assert round(conversion.rate_per_target("MYR", "SGD", 2026, 10), 4) == 3.1765
    assert round(conversion.rate_per_target("USD", "SGD", 2026, 10), 4) == 0.7802


# reimbursement currency amount

def test_reimbursement_in_idr_of_a_myr_receipt_in_october():
    sgd = conversion.convert(55, "MYR", 2026, 10)
    assert sgd == pytest.approx(55 * 4488.46 / 14257.56, rel=1e-12)
    assert round(sgd, 4) == 17.3147
    idr = sgd * conversion.rate_per_target("IDR", "SGD", 2026, 10)
    assert round(idr, 2) == 246_865.30
    assert idr == pytest.approx(conversion.convert(55, "MYR", 2026, 10, target_currency="IDR"), rel=1e-12)
