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


def test_rate_per_target_from_the_committed_cache():
    assert convert.rate_per_target("SGD", "SGD", 2026, 9) == 1.0
    assert convert.rate_per_target("IDR", "SGD", 2026, 9) == 14143.4
    myr = convert.rate_per_target("MYR", "SGD", 2026, 9)
    assert math.isclose(myr, 3.187898814, rel_tol=1e-6)
    assert math.isclose(convert.rate_per_target("USD", "SGD", 2026, 9), 0.7819221483, rel_tol=1e-6)
    assert convert.rate_per_target("RM", "SGD", 2026, 9) == myr


def test_same_currency_makes_no_lookup():
    assert convert.rate_per_target(" rm ", "MYR", 2026, 11) == 1.0  # November is not cached; the fetch is refused


def test_october_reimbursement_in_idr():
    sgd = convert.convert(55, "MYR", 2026, 10)
    assert round(sgd, 4) == 17.3147
    idr = sgd * convert.rate_per_target("IDR", "SGD", 2026, 10)
    assert idr == pytest.approx(246_865.30)
    assert convert.convert(55, "MYR", 2026, 10, target_currency="IDR") == pytest.approx(idr)
