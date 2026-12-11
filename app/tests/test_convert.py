from datetime import date

import pytest

import bi_rates
import convert

SEPTEMBER = {"SGD": 14143.4, "MYR": 4436.59, "USD": 18087.99}


def stub(code, year, month):
    assert (year, month) == (2026, 9)
    return SEPTEMBER[code]


@pytest.fixture
def committed_cache(monkeypatch):
    monkeypatch.setattr(bi_rates, "today", lambda: date(2026, 12, 11))


def test_claim_month_is_the_month_with_most_receipts():
    assert convert.claim_month(["2026-09-30", "2026-09-12", "2026-10-02"]) == "2026-09"


def test_claim_month_tie_goes_to_the_later_month():
    assert convert.claim_month(["2026-09-30", "2026-10-02"]) == "2026-10"


def test_claim_month_skips_empty_none_and_malformed_dates():
    assert convert.claim_month(["", None, "2026-1"]) == ""
    assert convert.claim_month([]) == ""
    assert convert.claim_month(["2026-1", "2026-09-04", "x"]) == "2026-09"


def test_claim_month_with_48_september_and_6_october_receipts():
    dates = [f"2026-09-{d % 30 + 1:02d}" for d in range(48)] + [f"2026-10-{d + 1:02d}" for d in range(6)]
    assert convert.claim_month(dates) == "2026-09"


def test_convert_myr_to_sgd_through_idr():
    assert convert.convert(100, "MYR", 2026, 9, rate_lookup=stub) == pytest.approx(100 / 3.187898814, rel=1e-9)
    assert convert.convert(100, "MYR", 2026, 9, rate_lookup=stub) == pytest.approx(31.3686242, rel=1e-8)


def test_convert_rm_converts_as_myr():
    assert convert.convert(100, "RM", 2026, 9, rate_lookup=stub) == convert.convert(100, "MYR", 2026, 9, rate_lookup=stub)


def test_convert_idr_source_and_idr_target_make_no_idr_lookup():
    seen = []

    def recording(code, year, month):
        seen.append(code)
        return stub(code, year, month)

    assert convert.convert(1_000_000, "IDR", 2026, 9, rate_lookup=recording) == pytest.approx(1_000_000 / 14143.4, rel=1e-9)
    assert convert.convert(1_000_000, "idr", 2026, 9, rate_lookup=recording) == pytest.approx(70.7043568, rel=1e-8)
    assert convert.convert(100, "USD", 2026, 9, target_currency="IDR", rate_lookup=recording) == pytest.approx(1_808_799.0)
    assert convert.convert(100, "USD", 2026, 9, target_currency="idr", rate_lookup=recording) == pytest.approx(1_808_799.0)
    assert seen == ["SGD", "SGD", "USD", "USD"]


def test_convert_refuses_inr():
    with pytest.raises(bi_rates.UnsupportedCurrency):
        convert.convert(100, "INR", 2026, 9, rate_lookup=stub)


def test_convert_defaults_to_the_bank_indonesia_monthly_rate(committed_cache):
    assert convert.convert(100, "MYR", 2026, 9) == pytest.approx(100 * 4436.59 / 14143.4, rel=1e-12)


def test_rate_per_target_from_the_committed_cache(committed_cache):
    assert convert.rate_per_target("SGD", "SGD", 2026, 9) == 1.0
    assert convert.rate_per_target("IDR", "SGD", 2026, 9) == 14143.4
    assert convert.rate_per_target("MYR", "SGD", 2026, 9) == pytest.approx(3.187898814, rel=1e-6)
    assert convert.rate_per_target("USD", "SGD", 2026, 9) == pytest.approx(0.7819221483, rel=1e-6)
    assert convert.rate_per_target("RM", "SGD", 2026, 9) == convert.rate_per_target("MYR", "SGD", 2026, 9)


def test_rate_per_target_for_the_same_currency_makes_no_lookup():
    # The conftest guard refuses any fetch, and January 2027 is not in the cache.
    assert convert.rate_per_target("rm", "MYR", 2027, 1) == 1.0


def test_reimbursement_in_idr_for_october(committed_cache):
    sgd = convert.convert(55, "MYR", 2026, 10)
    assert round(sgd, 4) == 17.3147
    idr = sgd * convert.rate_per_target("IDR", "SGD", 2026, 10)
    assert round(idr, 2) == 246_865.30
    assert idr == pytest.approx(convert.convert(55, "MYR", 2026, 10, target_currency="IDR"), rel=1e-12)


def test_code_strips_uppercases_applies_aliases_and_maps_none_to_empty():
    assert convert.code(" rm ") == "MYR"
    assert convert.code("sgd") == "SGD"
    assert convert.code(None) == ""
