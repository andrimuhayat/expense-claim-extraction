"""Claim month and conversion rules: every receipt converts at the claim month's rate, through IDR."""
from __future__ import annotations

import re
from collections import Counter
from typing import Callable

import bi_rates

DEFAULT_TARGET_CURRENCY = "SGD"

_MONTH = re.compile(r"^\d{4}-\d{2}$")


def claim_month(dates: list[str | None]) -> str:
    """The month with the most receipts as "YYYY-MM"; a tie goes to the later month; "" when none is usable."""
    counts = Counter(d[:7] for d in dates if d and _MONTH.match(d[:7]))
    return max(counts, key=lambda month: (counts[month], month)) if counts else ""


def _is_idr(currency: str) -> bool:
    return str(currency).strip().upper() == "IDR"


def convert(amount: float, source_currency: str, year: int, month: int,
            target_currency: str = DEFAULT_TARGET_CURRENCY,
            rate_lookup: Callable[[str, int, int], float] | None = None) -> float:
    """The amount in the target currency at the month's rates, unrounded. IDR needs no lookup."""
    rate = rate_lookup or bi_rates.monthly_sell_rate  # looked up at call time so tests can patch it
    in_idr = amount if _is_idr(source_currency) else amount * rate(
        bi_rates.normalize_currency(source_currency), year, month)
    if _is_idr(target_currency):
        return in_idr
    return in_idr / rate(bi_rates.normalize_currency(target_currency), year, month)


def code(currency: str | None) -> str:
    if currency is None:
        return ""
    upper = currency.strip().upper()
    return bi_rates.ALIASES.get(upper, upper)


def rate_per_target(currency: str, target: str, year: int, month: int) -> float:
    """Units of currency per 1 unit of target: the divisor the claim file uses."""
    if code(currency) == code(target):
        return 1.0

    def bi(c: str) -> float:
        return 1.0 if code(c) == "IDR" else bi_rates.monthly_sell_rate(c, year, month)

    return bi(target) / bi(currency)
