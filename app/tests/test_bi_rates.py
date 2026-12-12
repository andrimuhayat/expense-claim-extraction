from datetime import date

import pytest

import bi_rates


def test_parse_chart_data_maps_each_day_to_its_sell_rate():
    rates = bi_rates.parse_chart_data({"categories": ["Sep 01, 2026", "Sep 02, 2026", "Sep 03, 2026", "Sep 30, 2026"],
                                       "sell": [14016.61, 13999.39, 14027.85, 14143.4]})
    assert len(rates) == 4 and rates[date(2026, 9, 30)] == 14143.4


def test_parse_chart_data_divides_jpy_by_its_quote_unit():
    rates = bi_rates.parse_chart_data({"categories": ["Oct 01, 2026", "Oct 02, 2026"], "sell": [11351.87, 11587.69]}, "JPY")
    assert list(rates.values()) == pytest.approx([113.5187, 115.8769])


def test_parse_chart_data_skips_a_day_without_a_sell_value():
    assert bi_rates.parse_chart_data({"categories": ["Sep 01, 2026", "Sep 02, 2026"], "sell": [14016.61, None]}) == {
        date(2026, 9, 1): 14016.61}


def test_normalize_currency_applies_case_spaces_and_aliases():
    assert bi_rates.normalize_currency("rm") == "MYR"
    assert bi_rates.normalize_currency(" sgd ") == "SGD"
    assert len(bi_rates.SUPPORTED_CURRENCIES) == 26
    assert all(bi_rates.normalize_currency(c) == c for c in bi_rates.SUPPORTED_CURRENCIES)


@pytest.mark.parametrize("currency", ["INR", "IDR", "", None])
def test_a_currency_bank_indonesia_does_not_quote_is_unsupported(currency):
    with pytest.raises(bi_rates.UnsupportedCurrency):
        bi_rates.normalize_currency(currency)


def test_unsupported_text_names_the_currency_as_given():
    with pytest.raises(ValueError) as exc:
        bi_rates.normalize_currency("inr")
    assert str(exc.value) == "Bank Indonesia Kurs Transaksi does not quote 'inr'; enter its rate manually."
