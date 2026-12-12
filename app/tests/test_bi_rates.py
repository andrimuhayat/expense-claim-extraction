import subprocess
import sys
import types
from datetime import date
from pathlib import Path
from unittest import mock

import pytest

import bi_rates
from bi_rates import fetch_daily_sell_rates as real_fetch  # bound before the autouse guard replaces it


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


@pytest.fixture
def chrome(monkeypatch):
    sync_playwright = mock.MagicMock()
    module = types.ModuleType("playwright.sync_api")
    module.sync_playwright = sync_playwright
    monkeypatch.setitem(sys.modules, "playwright", types.ModuleType("playwright"))
    monkeypatch.setitem(sys.modules, "playwright.sync_api", module)
    p = sync_playwright.return_value.__enter__.return_value
    return p, p.chromium.launch.return_value, p.chromium.launch.return_value.new_page.return_value


def test_fetch_reads_the_sell_series_in_installed_chrome_and_closes_it(chrome):
    p, browser, page = chrome
    page.evaluate.return_value = {"categories": ["Sep 01, 2026"], "sell": [14016.61]}
    assert real_fetch("SGD", 2026, 9) == {date(2026, 9, 1): 14016.61}
    p.chromium.launch.assert_called_once_with(channel="chrome", headless=False)
    browser.close.assert_called_once()


@pytest.mark.parametrize("chart", [None, {"categories": ["Sep 01, 2026"], "sell": None}])
def test_fetch_without_a_chart_raises_and_still_closes_the_browser(chrome, chart):
    _, browser, page = chrome
    page.evaluate.return_value = chart
    with pytest.raises(RuntimeError) as exc:
        real_fetch("SGD", 2026, 9)
    assert str(exc.value) == ("Bank Indonesia's page returned no chart for SGD 2026-09; "
                              "its page structure may have changed since this module was written.")
    browser.close.assert_called_once()


def test_no_test_reaches_bank_indonesia():
    with pytest.raises(pytest.fail.Exception, match="Bank Indonesia"):
        bi_rates.fetch_daily_sell_rates("SGD", 2026, 9)


def test_importing_bi_rates_does_not_load_playwright():
    out = subprocess.run([sys.executable, "-c", "import sys, bi_rates; print('playwright' in sys.modules)"],
                         cwd=Path(bi_rates.__file__).parent, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"
