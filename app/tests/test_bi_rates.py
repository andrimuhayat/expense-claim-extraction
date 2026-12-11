import json
import re
from datetime import date

import pytest

import bi_rates


def test_parse_chart_data_keys_sell_values_by_date():
    out = bi_rates.parse_chart_data({"categories": ["Sep 01, 2026", "Sep 02, 2026", "Sep 03, 2026", "Sep 30, 2026"],
                                     "sell": [14016.61, 13999.39, 14027.85, 14143.4]})
    assert len(out) == 4
    assert out[date(2026, 9, 30)] == 14143.4


def test_parse_chart_data_divides_jpy_by_its_quote_unit():
    out = bi_rates.parse_chart_data({"categories": ["Oct 01, 2026", "Oct 02, 2026"],
                                     "sell": [11351.87, 11587.69]}, "JPY")
    assert out[date(2026, 10, 1)] == pytest.approx(113.5187)
    assert out[date(2026, 10, 2)] == pytest.approx(115.8769)


def test_normalize_currency_applies_alias_and_case():
    assert bi_rates.normalize_currency("rm") == "MYR"
    assert all(bi_rates.normalize_currency(c) == c for c in bi_rates.SUPPORTED_CURRENCIES)


def test_normalize_currency_refuses_inr_with_the_manual_rate_text():
    with pytest.raises(bi_rates.UnsupportedCurrency,
                       match=re.escape("Bank Indonesia Kurs Transaksi does not quote 'INR'; enter its rate manually.")):
        bi_rates.normalize_currency("INR")


def test_unsupported_currency_is_a_value_error():
    assert issubclass(bi_rates.UnsupportedCurrency, ValueError)


def test_apply_rule_takes_the_highest_daily_rate_under_max():
    assert bi_rates.apply_rule({date(2026, 9, 1): 1.0, date(2026, 9, 2): 3.0}) == 3.0


def test_apply_rule_takes_the_mean_under_avg(monkeypatch):
    monkeypatch.setattr(bi_rates, "RATE_RULE", "avg")
    assert bi_rates.apply_rule({date(2026, 9, 1): 1.0, date(2026, 9, 2): 3.0}) == 2.0


DEC_11 = date(2026, 12, 11)


@pytest.fixture
def fake_fetch(monkeypatch):
    calls = []

    def fetch(currency, year, month, headless=False):
        calls.append((currency, year, month))
        return {date(year, month, 1): 14100.0}

    monkeypatch.setattr(bi_rates, "fetch_daily_sell_rates", fetch)
    return calls


@pytest.fixture
def tmp_cache(monkeypatch, tmp_path):
    cache = tmp_path / "cache.json"
    monkeypatch.setattr(bi_rates, "CACHE_PATH", cache)
    monkeypatch.setattr(bi_rates, "today", lambda: DEC_11)
    return cache


def test_monthly_sell_rate_reads_closed_months_from_the_committed_cache(monkeypatch):
    monkeypatch.setattr(bi_rates, "today", lambda: DEC_11)
    assert bi_rates.monthly_sell_rate("SGD", 2026, 9) == 14143.4
    assert bi_rates.monthly_sell_rate("RM", 2026, 9) == 4436.59
    assert bi_rates.monthly_sell_rate("USD", 2026, 10) == 18273.92


def test_closed_month_is_fetched_once_and_written_to_disk(tmp_cache, fake_fetch):
    for cur in ("SGD", "SGD", "sgd"):
        bi_rates.daily_sell_rates(cur, 2026, 9)
    assert len(fake_fetch) == 1
    assert json.loads(tmp_cache.read_text()) == {"SGD:2026-09": {"2026-09-01": 14100.0}}


def test_closed_month_is_read_from_disk_after_the_memory_cache_is_cleared(monkeypatch, tmp_cache, fake_fetch):
    bi_rates.daily_sell_rates("SGD", 2026, 9)
    monkeypatch.setattr(bi_rates, "_MEMORY_CACHE", {})
    assert bi_rates.daily_sell_rates("SGD", 2026, 9) == {date(2026, 9, 1): 14100.0}
    assert len(fake_fetch) == 1


def test_running_month_is_fetched_again_each_day_and_never_written(monkeypatch, tmp_cache, fake_fetch):
    bi_rates.daily_sell_rates("SGD", 2026, 12)
    bi_rates.daily_sell_rates("SGD", 2026, 12)
    assert len(fake_fetch) == 1
    monkeypatch.setattr(bi_rates, "today", lambda: date(2026, 12, 12))
    bi_rates.daily_sell_rates("SGD", 2026, 12)
    assert len(fake_fetch) == 2
    assert not tmp_cache.exists()


def test_unreadable_cache_counts_as_empty_and_write_failure_is_ignored(monkeypatch, tmp_path, fake_fetch):
    monkeypatch.setattr(bi_rates, "CACHE_PATH", tmp_path)
    monkeypatch.setattr(bi_rates, "today", lambda: DEC_11)
    assert bi_rates.daily_sell_rates("SGD", 2026, 9) == {date(2026, 9, 1): 14100.0}


def test_corrupt_cache_file_counts_as_empty(tmp_cache, fake_fetch):
    tmp_cache.write_text("not json")
    assert bi_rates.daily_sell_rates("SGD", 2026, 9) == {date(2026, 9, 1): 14100.0}
    assert len(fake_fetch) == 1


def test_empty_fetch_raises_and_caches_nothing(monkeypatch, tmp_cache):
    calls = []
    monkeypatch.setattr(bi_rates, "fetch_daily_sell_rates", lambda *a, **k: calls.append(a) or {})
    for _ in range(2):
        with pytest.raises(RuntimeError, match=re.escape("Bank Indonesia published no SGD rate for 2026-09.")):
            bi_rates.daily_sell_rates("SGD", 2026, 9)
    assert len(calls) == 2
    assert not tmp_cache.exists()


def test_daily_sell_rates_returns_dates_oldest_first(monkeypatch, tmp_cache):
    monkeypatch.setattr(bi_rates, "fetch_daily_sell_rates",
                        lambda *a, **k: {date(2026, 9, 2): 2.0, date(2026, 9, 1): 1.0})
    assert list(bi_rates.daily_sell_rates("SGD", 2026, 9)) == [date(2026, 9, 1), date(2026, 9, 2)]


def test_cache_file_that_is_not_an_object_counts_as_empty(tmp_cache, fake_fetch):
    tmp_cache.write_text("[]")
    assert bi_rates.daily_sell_rates("SGD", 2026, 9) == {date(2026, 9, 1): 14100.0}
    assert json.loads(tmp_cache.read_text()) == {"SGD:2026-09": {"2026-09-01": 14100.0}}
