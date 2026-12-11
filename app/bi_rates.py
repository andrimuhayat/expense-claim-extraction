"""Bank Indonesia Kurs Transaksi: the daily Sell rate per currency and month.

Bank Indonesia publishes no API, so the series is read from its public page with
Playwright. Closed months are cached on disk in `.bi_daily_cache.json`; the running
month is read again on the first lookup of each day.
"""
from __future__ import annotations

import calendar
import json
from datetime import date, datetime
from pathlib import Path

SUPPORTED_CURRENCIES = {
    "AED", "AUD", "BND", "CAD", "CHF", "CNH", "CNY", "DKK", "EUR", "GBP",
    "HKD", "JPY", "KRW", "KWD", "LAK", "MYR", "NOK", "NZD", "PGK", "PHP",
    "SAR", "SEK", "SGD", "THB", "USD", "VND",
}
ALIASES = {"RM": "MYR"}        # the template's currency dropdown offers RM
QUOTE_UNITS = {"JPY": 100}     # Bank Indonesia quotes JPY per 100 yen

RATE_RULE = "max"
RATE_RULE_TEXT = {
    "max": "Bank Indonesia Kurs Transaksi, Sell, highest daily rate in the claim month",
    "avg": "Bank Indonesia Kurs Transaksi, Sell, average of the claim month's daily rates",
}

SOURCE_URL = "https://www.bi.go.id/en/statistik/informasi-kurs/transaksi-bi/Default.aspx"
_CONTROL = "#ctl00_ctl51_g_77b72e89_2f08_4fc3_9f8f_abc02ffe7737_ctl00_"
CURRENCY_SELECT = _CONTROL + "ddlmatauang1"
SEARCH_BUTTON = _CONTROL + "btnSearch1"
_TIMEOUT_MS = 30_000
_STEP_PAUSE_MS = 300

# Module-level so tests can point the cache at a temporary folder and reset memory.
CACHE_PATH = Path(__file__).parent / ".bi_daily_cache.json"
_memory: dict[str, dict[date, float]] = {}


def today() -> date:
    """The clock. Tests replace it."""
    return date.today()


class UnsupportedCurrency(ValueError):
    """Bank Indonesia's Kurs Transaksi quotes no rate for this currency."""


def normalize_currency(currency: str) -> str:
    code = ALIASES.get(currency.upper(), currency.upper())
    if code not in SUPPORTED_CURRENCIES:
        raise UnsupportedCurrency(
            f"Bank Indonesia Kurs Transaksi does not quote '{currency}'; enter its rate manually.")
    return code


def parse_chart_data(data: dict, code: str = "") -> dict[date, float]:
    unit = QUOTE_UNITS.get(code, 1)
    return {datetime.strptime(day, "%b %d, %Y").date(): value / unit
            for day, value in zip(data["categories"], data["sell"])}


_SET_PERIOD_JS = """() => {
  const el = document.querySelector('#selectPeriod');
  el.value = 'range';
  el.dispatchEvent(new Event('change', {bubbles: true}));
}"""

_SET_DATES_JS = """([from, to]) => {
  document.querySelector('#txtFrom')._flatpickr.setDate(from, true);
  document.querySelector('#txtTo')._flatpickr.setDate(to, true);
}"""

_READ_CHART_JS = """() => {
  const charts = (window.Highcharts && window.Highcharts.charts || []).filter(c => c && c.series.length);
  if (!charts.length) return null;
  const chart = charts[0];
  const sell = chart.series.find(s => /sell/i.test(s.name));
  return {categories: chart.xAxis[0].categories, sell: sell ? sell.data.map(p => p.y) : null};
}"""


def _sync_playwright():
    from playwright.sync_api import sync_playwright
    return sync_playwright()


def fetch_daily_sell_rates(currency: str, year: int, month: int, headless: bool = False) -> dict[date, float]:
    """Read one month of daily Sell rates from Bank Indonesia's page.

    The site's firewall resets headless and bundled-Chromium connections, so this
    drives the installed Google Chrome with a visible window.
    """
    code = normalize_currency(currency)
    first = date(year, month, 1)
    last = date(year, month, calendar.monthrange(year, month)[1])
    with _sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=headless)
        try:
            page = browser.new_page()
            page.goto(SOURCE_URL, wait_until="networkidle", timeout=_TIMEOUT_MS)
            page.evaluate(_SET_PERIOD_JS)
            page.wait_for_timeout(_STEP_PAUSE_MS)
            page.select_option(CURRENCY_SELECT, label=code)
            page.wait_for_timeout(_STEP_PAUSE_MS)
            page.evaluate(_SET_DATES_JS, [first.isoformat(), last.isoformat()])
            page.wait_for_timeout(_STEP_PAUSE_MS)
            with page.expect_navigation(wait_until="networkidle", timeout=_TIMEOUT_MS):
                page.click(SEARCH_BUTTON)
            chart = page.evaluate(_READ_CHART_JS)
        finally:
            browser.close()
    if not chart or not chart.get("sell"):
        raise RuntimeError(
            f"Bank Indonesia's page returned no chart for {code} {year:04d}-{month:02d}; "
            "its page structure may have changed since this module was written.")
    return parse_chart_data(chart, code)


def _read_disk() -> dict:
    try:
        data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_disk(key: str, rates: dict[date, float]) -> None:
    data = _read_disk()
    data[key] = {day.isoformat(): value for day, value in rates.items()}
    try:
        CACHE_PATH.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    except OSError:
        pass


def daily_sell_rates(currency: str, year: int, month: int, headless: bool = False) -> dict[date, float]:
    """Every published day of the month, oldest first, in IDR per 1 unit."""
    code = normalize_currency(currency)
    month_key = f"{code}:{year:04d}-{month:02d}"
    now = today()
    closed = (year, month) < (now.year, now.month)
    memory_key = f"daily:{month_key}" if closed else f"daily:{month_key}@{now.isoformat()}"

    if memory_key in _memory:
        return _memory[memory_key]
    if closed:
        stored = _read_disk().get(month_key)
        if stored:
            rates = {date.fromisoformat(day): float(value) for day, value in sorted(stored.items())}
            _memory[memory_key] = rates
            return rates

    fetched = fetch_daily_sell_rates(code, year, month, headless=headless)
    if not fetched:
        raise RuntimeError(f"Bank Indonesia published no {code} rate for {year:04d}-{month:02d}.")
    rates = dict(sorted(fetched.items()))
    _memory[memory_key] = rates
    if closed:
        _write_disk(month_key, rates)
    return rates


def apply_rule(rates: dict[date, float]) -> float:
    values = list(rates.values())
    if RATE_RULE == "avg":
        return sum(values) / len(values)
    return max(values)


def monthly_sell_rate(currency: str, year: int, month: int) -> float:
    """The claim month's rate under RATE_RULE, in IDR per 1 unit."""
    return apply_rule(daily_sell_rates(currency, year, month))
