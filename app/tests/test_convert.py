import math

import pytest

import bi_rates
import convert


def stub(code, year, month):
    assert (year, month) == (2026, 9)
    return {"SGD": 14143.4, "MYR": 4436.59, "USD": 18087.99}[code]


def test_claim_month_is_the_month_with_most_receipts():
    assert convert.claim_month(["2026-09-30", "2026-09-12", "2026-10-02"]) == "2026-09"
    assert convert.claim_month([f"2026-09-{d % 30 + 1:02d}" for d in range(48)] + ["2026-10-01"] * 6) == "2026-09"


def test_claim_month_tie_goes_to_the_later_month():
    assert convert.claim_month(["2026-09-30", "2026-10-02"]) == "2026-10"


def test_claim_month_skips_unusable_dates():
    assert convert.claim_month(["", None, "2026-1"]) == ""
    assert convert.claim_month(["2026-1", "2026-09-05"]) == "2026-09"


def test_myr_and_its_alias_convert_to_sgd_through_idr():
    sgd = convert.convert(100, "MYR", 2026, 9, rate_lookup=stub)
    assert math.isclose(sgd, 100 / 3.187898814, rel_tol=1e-9)
    assert convert.convert(100, "RM", 2026, 9, rate_lookup=stub) == sgd


def test_idr_on_either_side_makes_no_lookup():
    assert math.isclose(convert.convert(1_000_000, "idr", 2026, 9, rate_lookup=stub), 1_000_000 / 14143.4, rel_tol=1e-12)
    assert convert.convert(100, "USD", 2026, 9, target_currency="IDR", rate_lookup=stub) == pytest.approx(1_808_799.0)


def test_inr_is_unsupported():
    with pytest.raises(bi_rates.UnsupportedCurrency):
        convert.convert(100, "INR", 2026, 9, rate_lookup=stub)


def test_code_strips_upper_cases_and_applies_aliases():
    assert (convert.code(" rm "), convert.code(None)) == ("MYR", "")
