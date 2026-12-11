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
