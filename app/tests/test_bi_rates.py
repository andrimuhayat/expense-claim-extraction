import json
from datetime import date

import pytest

import bi_rates

# Kept before the autouse fixture replaces it, so the browser steps can run against a fake.
REAL_FETCH = bi_rates.fetch_daily_sell_rates


# parse_chart_data

def test_parse_chart_data_keys_each_sell_value_by_its_date():
    rates = bi_rates.parse_chart_data({
        "categories": ["Sep 01, 2026", "Sep 02, 2026", "Sep 03, 2026", "Sep 30, 2026"],
        "sell": [14016.61, 13999.39, 14027.85, 14143.4],
    })
    assert len(rates) == 4
    assert all(isinstance(day, date) for day in rates)
    assert rates[date(2026, 9, 30)] == 14143.4


def test_parse_chart_data_divides_jpy_by_its_quote_unit_of_100():
    rates = bi_rates.parse_chart_data(
        {"categories": ["Oct 01, 2026", "Oct 02, 2026"], "sell": [11351.87, 11587.69]}, "JPY")
    assert rates[date(2026, 10, 1)] == pytest.approx(113.5187, rel=1e-12)
    assert rates[date(2026, 10, 2)] == pytest.approx(115.8769, rel=1e-12)


@pytest.mark.parametrize("code", ["VND", "KRW", "LAK"])
def test_parse_chart_data_keeps_per_unit_quotes_unchanged(code):
    rates = bi_rates.parse_chart_data({"categories": ["Oct 01, 2026"], "sell": [0.69]}, code)
    assert rates == {date(2026, 10, 1): 0.69}


# normalize_currency

def test_normalize_currency_maps_rm_in_any_case_to_myr():
    assert bi_rates.normalize_currency("rm") == "MYR"


@pytest.mark.parametrize("code", sorted(bi_rates.SUPPORTED_CURRENCIES))
def test_normalize_currency_returns_every_supported_code_unchanged(code):
    assert bi_rates.normalize_currency(code) == code


def test_normalize_currency_rejects_inr_with_a_manual_rate_hint():
    with pytest.raises(bi_rates.UnsupportedCurrency) as info:
        bi_rates.normalize_currency("inr")
    assert isinstance(info.value, ValueError)
    assert str(info.value) == "Bank Indonesia Kurs Transaksi does not quote 'inr'; enter its rate manually."


def test_idr_is_not_in_the_supported_set():
    assert "IDR" not in bi_rates.SUPPORTED_CURRENCIES


# monthly_sell_rate from the committed cache (the fetch is refused by conftest)

def test_monthly_sell_rate_reads_sgd_september_from_the_committed_cache():
    assert bi_rates.monthly_sell_rate("SGD", 2026, 9) == 14143.4


def test_monthly_sell_rate_reads_rm_as_myr_from_the_committed_cache():
    assert bi_rates.monthly_sell_rate("RM", 2026, 9) == 4436.59


def test_monthly_sell_rate_reads_usd_october_from_the_committed_cache():
    assert bi_rates.monthly_sell_rate("USD", 2026, 10) == 18273.92


def test_daily_sell_rates_returns_every_cached_day_oldest_first():
    rates = bi_rates.daily_sell_rates("SGD", 2026, 9)
    assert len(rates) == 22
    assert list(rates) == sorted(rates)
    assert next(iter(rates)) == date(2026, 9, 1)


# apply_rule

def test_apply_rule_takes_the_highest_daily_rate_under_max():
    assert bi_rates.RATE_RULE == "max"
    assert bi_rates.apply_rule({date(2026, 9, 1): 2.0, date(2026, 9, 2): 5.0, date(2026, 9, 3): 3.0}) == 5.0


def test_apply_rule_takes_the_mean_under_avg(monkeypatch):
    monkeypatch.setattr(bi_rates, "RATE_RULE", "avg")
    assert bi_rates.apply_rule({date(2026, 9, 1): 2.0, date(2026, 9, 2): 4.0}) == 3.0


# caches

@pytest.fixture
def temp_cache(monkeypatch, tmp_path):
    path = tmp_path / "cache.json"
    monkeypatch.setattr(bi_rates, "CACHE_PATH", path)
    monkeypatch.setattr(bi_rates, "_memory", {})
    monkeypatch.setattr(bi_rates, "today", lambda: date(2026, 12, 11))
    return path


@pytest.fixture
def fetches(monkeypatch):
    calls = []

    def fake(code, year, month, headless=False):
        calls.append((code, year, month))
        return {date(year, month, 1): 14100.0}

    monkeypatch.setattr(bi_rates, "fetch_daily_sell_rates", fake)
    return calls


def test_closed_month_is_fetched_once_and_written_to_disk(temp_cache, fetches):
    bi_rates.daily_sell_rates("SGD", 2026, 9)
    bi_rates.daily_sell_rates("sgd", 2026, 9)
    bi_rates.daily_sell_rates("SGD", 2026, 9)
    assert fetches == [("SGD", 2026, 9)]
    assert json.loads(temp_cache.read_text()) == {"SGD:2026-09": {"2026-09-01": 14100.0}}


def test_closed_month_is_read_from_disk_after_the_memory_cache_is_cleared(temp_cache, fetches, monkeypatch):
    bi_rates.daily_sell_rates("SGD", 2026, 9)
    monkeypatch.setattr(bi_rates, "_memory", {})
    assert bi_rates.daily_sell_rates("SGD", 2026, 9) == {date(2026, 9, 1): 14100.0}
    assert len(fetches) == 1


def test_disk_cache_is_written_with_indent_and_sorted_keys(temp_cache, fetches):
    bi_rates.daily_sell_rates("USD", 2026, 9)
    bi_rates.daily_sell_rates("SGD", 2026, 9)
    data = json.loads(temp_cache.read_text())
    assert temp_cache.read_text() == json.dumps(data, indent=2, sort_keys=True)


def test_running_month_is_fetched_once_per_day_and_never_written(temp_cache, fetches, monkeypatch):
    bi_rates.daily_sell_rates("SGD", 2026, 12)
    bi_rates.daily_sell_rates("SGD", 2026, 12)
    assert len(fetches) == 1
    monkeypatch.setattr(bi_rates, "today", lambda: date(2026, 12, 12))
    bi_rates.daily_sell_rates("SGD", 2026, 12)
    assert len(fetches) == 2
    assert not temp_cache.exists()


def test_running_month_ignores_a_disk_entry(temp_cache, fetches):
    temp_cache.write_text(json.dumps({"SGD:2026-12": {"2026-12-01": 1.0}}))
    assert bi_rates.daily_sell_rates("SGD", 2026, 12) == {date(2026, 12, 1): 14100.0}
    assert len(fetches) == 1


def test_unreadable_disk_cache_counts_as_empty(temp_cache, fetches):
    temp_cache.write_text("not json")
    assert bi_rates.daily_sell_rates("SGD", 2026, 9) == {date(2026, 9, 1): 14100.0}
    assert len(fetches) == 1


def test_failed_disk_write_is_ignored(monkeypatch, tmp_path, fetches):
    monkeypatch.setattr(bi_rates, "CACHE_PATH", tmp_path / "missing-folder" / "cache.json")
    monkeypatch.setattr(bi_rates, "_memory", {})
    monkeypatch.setattr(bi_rates, "today", lambda: date(2026, 12, 11))
    assert bi_rates.daily_sell_rates("SGD", 2026, 9) == {date(2026, 9, 1): 14100.0}


def test_empty_fetch_raises_runtime_error(temp_cache, monkeypatch):
    monkeypatch.setattr(bi_rates, "fetch_daily_sell_rates", lambda *a, **k: {})
    with pytest.raises(RuntimeError) as info:
        bi_rates.daily_sell_rates("SGD", 2026, 9)
    assert str(info.value) == "Bank Indonesia published no SGD rate for 2026-09."
    assert not temp_cache.exists()


def test_daily_sell_rates_rejects_an_unsupported_currency_before_fetching(temp_cache, fetches):
    with pytest.raises(bi_rates.UnsupportedCurrency):
        bi_rates.daily_sell_rates("INR", 2026, 9)
    assert fetches == []


# fetch_daily_sell_rates against a fake browser

class FakePage:
    def __init__(self, chart):
        self.chart = chart
        self.calls = []

    def goto(self, url, **kwargs):
        self.calls.append(("goto", url, kwargs))

    def wait_for_load_state(self, state, **kwargs):
        self.calls.append(("wait_for_load_state", state, kwargs))

    def wait_for_timeout(self, ms):
        self.calls.append(("wait_for_timeout", ms))

    def select_option(self, selector, **kwargs):
        self.calls.append(("select_option", selector, kwargs))

    def click(self, selector, **kwargs):
        self.calls.append(("click", selector))

    def expect_navigation(self, **kwargs):
        page = self

        class Nav:
            def __enter__(self):
                page.calls.append(("expect_navigation", kwargs))

            def __exit__(self, *exc):
                return False

        return Nav()

    def evaluate(self, script, arg=None):
        self.calls.append(("evaluate", arg))
        if "Highcharts" in script:
            return self.chart
        return None


class FakeBrowser:
    def __init__(self, page):
        self.page = page
        self.closed = False

    def new_page(self):
        return self.page

    def close(self):
        self.closed = True


class FakePlaywright:
    def __init__(self, browser):
        self.browser = browser
        self.launch_kwargs = None
        outer = self

        class Chromium:
            def launch(self, **kwargs):
                outer.launch_kwargs = kwargs
                return outer.browser

        self.chromium = Chromium()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def fake_playwright(monkeypatch, chart):
    page = FakePage(chart)
    browser = FakeBrowser(page)
    playwright = FakePlaywright(browser)
    monkeypatch.setattr(bi_rates, "_sync_playwright", lambda: playwright)
    return playwright, browser, page


def test_fetch_reads_the_sell_series_from_the_chart(monkeypatch):
    chart = {"categories": ["Sep 01, 2026", "Sep 30, 2026"], "sell": [14016.61, 14143.4]}
    playwright, browser, page = fake_playwright(monkeypatch, chart)
    rates = REAL_FETCH("SGD", 2026, 9)
    assert rates == {date(2026, 9, 1): 14016.61, date(2026, 9, 30): 14143.4}
    assert playwright.launch_kwargs == {"channel": "chrome", "headless": False}
    assert browser.closed
    assert ("goto", bi_rates.SOURCE_URL, {"wait_until": "networkidle", "timeout": 30_000}) in page.calls
    assert ("select_option", bi_rates.CURRENCY_SELECT, {"label": "SGD"}) in page.calls
    assert ("click", bi_rates.SEARCH_BUTTON) in page.calls
    assert ("evaluate", ["2026-09-01", "2026-09-30"]) in page.calls


def test_fetch_without_a_chart_raises_and_closes_the_browser(monkeypatch):
    _, browser, _ = fake_playwright(monkeypatch, None)
    with pytest.raises(RuntimeError) as info:
        REAL_FETCH("SGD", 2026, 9)
    assert str(info.value) == ("Bank Indonesia's page returned no chart for SGD 2026-09; "
                               "its page structure may have changed since this module was written.")
    assert browser.closed


def test_fetch_without_a_sell_series_raises(monkeypatch):
    fake_playwright(monkeypatch, {"categories": ["Sep 01, 2026"], "sell": None})
    with pytest.raises(RuntimeError, match="returned no chart for SGD 2026-09"):
        REAL_FETCH("SGD", 2026, 9)


def test_tests_cannot_reach_the_bank_indonesia_page():
    with pytest.raises(AssertionError):
        bi_rates.fetch_daily_sell_rates("SGD", 2026, 11)
