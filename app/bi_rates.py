"""Bank Indonesia Kurs Transaksi Sell rates: IDR per 1 unit of a currency."""
from __future__ import annotations

from datetime import date, datetime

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
