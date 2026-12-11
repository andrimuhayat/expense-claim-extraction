"""Bank Indonesia Kurs Transaksi Sell rates per currency and month."""
from __future__ import annotations

import calendar
import json
from datetime import date, datetime
from pathlib import Path
from statistics import mean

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

# Closed months only; a test points this at a temporary folder.
CACHE_PATH = Path(__file__).parent / ".bi_daily_cache.json"
_MEMORY_CACHE: dict[str, dict[date, float]] = {}


def today() -> date:
    return date.today()


class UnsupportedCurrency(ValueError):
    """Bank Indonesia publishes no rate for this currency."""


def normalize_currency(currency: str) -> str:
    code = currency.strip().upper()
    code = ALIASES.get(code, code)
    if code not in SUPPORTED_CURRENCIES:
        raise UnsupportedCurrency(
            f"Bank Indonesia Kurs Transaksi does not quote '{currency}'; enter its rate manually.")
    return code


def parse_chart_data(data: dict, code: str = "") -> dict[date, float]:
    unit = QUOTE_UNITS.get(code, 1)
    return {datetime.strptime(day, "%b %d, %Y").date(): value / unit
            for day, value in zip(data["categories"], data["sell"])}


def apply_rule(rates: dict[date, float]) -> float:
    return mean(rates.values()) if RATE_RULE == "avg" else max(rates.values())


def fetch_daily_sell_rates(currency: str, year: int, month: int, headless: bool = False) -> dict[date, float]:
    """Read the month's daily Sell rates from Bank Indonesia's page with the installed Chrome."""
    from playwright.sync_api import sync_playwright  # lazy: the app and tests run without Playwright

    code = normalize_currency(currency)
    last_day = calendar.monthrange(year, month)[1]
    with sync_playwright() as pw:
        # The site's firewall resets headless and bundled-Chromium connections.
        browser = pw.chromium.launch(channel="chrome", headless=headless)
        try:
            page = browser.new_page()
            page.goto(SOURCE_URL, wait_until="networkidle", timeout=30000)
            page.evaluate("""() => { const s = document.querySelector('#selectPeriod');
                s.value = 'range'; s.dispatchEvent(new Event('change', {bubbles: true})); }""")
            page.wait_for_timeout(300)
            page.select_option(_CONTROL + "ddlmatauang1", label=code)
            page.wait_for_timeout(300)
            page.evaluate("""([y, m, last]) => {
                document.querySelector('#txtFrom')._flatpickr.setDate(new Date(y, m - 1, 1), true);
                document.querySelector('#txtTo')._flatpickr.setDate(new Date(y, m - 1, last), true); }""",
                          [year, month, last_day])
            page.wait_for_timeout(300)
            with page.expect_navigation(wait_until="networkidle", timeout=30000):
                page.click(_CONTROL + "btnSearch1")
            data = page.evaluate("""() => {
                const chart = (window.Highcharts && Highcharts.charts || []).find(c => c && c.series.length);
                const sell = chart && chart.series.find(s => /sell/i.test(s.name));
                return sell ? {categories: chart.xAxis[0].categories, sell: sell.yData} : null; }""")
        finally:
            browser.close()
    if not data:
        raise RuntimeError(f"Bank Indonesia's page returned no chart for {code} {year:04d}-{month:02d}; "
                           "its page structure may have changed since this module was written.")
    return parse_chart_data(data, code)


def _read_disk() -> dict:
    try:
        data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def daily_sell_rates(currency: str, year: int, month: int, headless: bool = False) -> dict[date, float]:
    """Every published day of the month, oldest first, in IDR per 1 unit."""
    code = normalize_currency(currency)
    period = f"{year:04d}-{month:02d}"
    now = today()
    closed = (year, month) < (now.year, now.month)
    disk_key = f"{code}:{period}"
    # The running month gains a rate every working day, so its memory entry lasts one day.
    memory_key = f"daily:{disk_key}" if closed else f"daily:{disk_key}@{now.isoformat()}"

    if memory_key in _MEMORY_CACHE:
        return _MEMORY_CACHE[memory_key]
    stored = _read_disk().get(disk_key) if closed else None
    if isinstance(stored, dict) and stored:
        rates = {date.fromisoformat(day): float(rate) for day, rate in stored.items()}
    else:
        rates = fetch_daily_sell_rates(code, year, month, headless=headless)
        if not rates:
            raise RuntimeError(f"Bank Indonesia published no {code} rate for {period}.")
        if closed:
            disk = _read_disk()
            disk[disk_key] = {day.isoformat(): rate for day, rate in rates.items()}
            try:
                CACHE_PATH.write_text(json.dumps(disk, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            except OSError:
                pass
    rates = dict(sorted(rates.items()))
    _MEMORY_CACHE[memory_key] = rates
    return rates


def monthly_sell_rate(currency: str, year: int, month: int) -> float:
    """The claim month's rate under RATE_RULE, in IDR per 1 unit."""
    return apply_rule(daily_sell_rates(currency, year, month))
