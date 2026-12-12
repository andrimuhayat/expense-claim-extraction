"""Bank Indonesia Kurs Transaksi Sell rates: IDR per 1 unit of a currency."""
from __future__ import annotations

import calendar
from datetime import date, datetime

BI_PAGE_URL = "https://www.bi.go.id/en/statistik/informasi-kurs/transaksi-bi/Default.aspx"
CURRENCY_SELECT = "#ctl00_ctl51_g_77b72e89_2f08_4fc3_9f8f_abc02ffe7737_ctl00_ddlmatauang1"
SEARCH_BUTTON = "#ctl00_ctl51_g_77b72e89_2f08_4fc3_9f8f_abc02ffe7737_ctl00_btnSearch1"
PAGE_TIMEOUT_MS = 30_000
SETTLE_MS = 300

_SELECT_RANGE_JS = """() => {
  const period = document.querySelector('#selectPeriod');
  period.value = 'range';
  period.dispatchEvent(new Event('change', {bubbles: true}));
}"""
_SET_DATES_JS = """([first, last]) => {
  document.querySelector('#txtFrom')._flatpickr.setDate(first, true);
  document.querySelector('#txtTo')._flatpickr.setDate(last, true);
}"""
_READ_CHART_JS = """() => {
  const chart = ((window.Highcharts && Highcharts.charts) || []).find(c => c && c.series && c.series.length);
  if (!chart) return null;
  const sell = chart.series.find(s => /sell/i.test(s.name));
  return {categories: chart.xAxis[0].categories, sell: sell ? sell.data.map(p => p.y) : null};
}"""

SUPPORTED_CURRENCIES = {
    "AED", "AUD", "BND", "CAD", "CHF", "CNH", "CNY", "DKK", "EUR", "GBP",
    "HKD", "JPY", "KRW", "KWD", "LAK", "MYR", "NOK", "NZD", "PGK", "PHP",
    "SAR", "SEK", "SGD", "THB", "USD", "VND",
}
ALIASES = {"RM": "MYR"}        # the template's currency dropdown offers RM
QUOTE_UNITS = {"JPY": 100}     # Bank Indonesia quotes JPY per 100 yen


class UnsupportedCurrency(ValueError):
    pass


def normalize_currency(currency: str) -> str:
    code = (currency or "").strip().upper()
    code = ALIASES.get(code, code)
    if code not in SUPPORTED_CURRENCIES:
        raise UnsupportedCurrency(f"Bank Indonesia Kurs Transaksi does not quote '{currency}'; enter its rate manually.")
    return code


def parse_chart_data(data: dict, code: str = "") -> dict[date, float]:
    unit = QUOTE_UNITS.get(code, 1)
    return {datetime.strptime(day, "%b %d, %Y").date(): value / unit
            for day, value in zip(data["categories"], data["sell"]) if value is not None}


def fetch_daily_sell_rates(currency: str, year: int, month: int, headless: bool = False) -> dict[date, float]:
    """Read one month's daily Sell series from Bank Indonesia's page in the installed Google Chrome."""
    from playwright.sync_api import sync_playwright  # here, so importing this module never needs Playwright

    code = normalize_currency(currency)
    first = date(year, month, 1)
    last = first.replace(day=calendar.monthrange(year, month)[1])
    with sync_playwright() as p:
        # The site's firewall resets headless and bundled-Chromium connections.
        browser = p.chromium.launch(channel="chrome", headless=headless)
        try:
            page = browser.new_page()
            page.goto(BI_PAGE_URL, wait_until="networkidle", timeout=PAGE_TIMEOUT_MS)
            page.evaluate(_SELECT_RANGE_JS)
            page.wait_for_timeout(SETTLE_MS)
            page.select_option(CURRENCY_SELECT, label=code)
            page.wait_for_timeout(SETTLE_MS)
            page.evaluate(_SET_DATES_JS, [first.isoformat(), last.isoformat()])
            page.wait_for_timeout(SETTLE_MS)
            with page.expect_navigation(wait_until="networkidle", timeout=PAGE_TIMEOUT_MS):
                page.click(SEARCH_BUTTON)
            data = page.evaluate(_READ_CHART_JS)
        finally:
            browser.close()
    if not data or not data.get("sell"):
        raise RuntimeError(f"Bank Indonesia's page returned no chart for {code} {year:04d}-{month:02d}; "
                           "its page structure may have changed since this module was written.")
    return parse_chart_data(data, code)
