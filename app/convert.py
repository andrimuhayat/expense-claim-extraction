"""Claim conversion rules: the claim month, conversion through IDR, and the rate per target."""
from __future__ import annotations

import re
from collections import Counter
from typing import Callable

import bi_rates

DEFAULT_TARGET_CURRENCY = "SGD"   # the template's "Amount in SGD" column
_YEAR_MONTH = re.compile(r"\d{4}-\d{2}")


def claim_month(dates: list[str | None]) -> str:
    """The month with the most receipts as "YYYY-MM", a tie going to the later month; "" when no date is usable."""
    counts = Counter(m for m in ((d or "")[:7] for d in dates) if _YEAR_MONTH.fullmatch(m))
    return max(counts, key=lambda m: (counts[m], m), default="")


def code(currency: str | None) -> str:
    upper = (currency or "").strip().upper()
    return bi_rates.ALIASES.get(upper, upper)


def convert(amount: float, source_currency: str, year: int, month: int,
            target_currency: str = DEFAULT_TARGET_CURRENCY,
            rate_lookup: Callable[[str, int, int], float] = bi_rates.monthly_sell_rate) -> float:
    """The amount in the target currency at the claim month's rates, through IDR, unrounded."""
    def idr_per_unit(currency: str) -> float:
        return 1.0 if code(currency) == "IDR" else rate_lookup(bi_rates.normalize_currency(currency), year, month)

    return amount * idr_per_unit(source_currency) / idr_per_unit(target_currency)


def rate_per_target(currency: str, target: str, year: int, month: int) -> float:
    """Units of `currency` per 1 unit of `target`, the divisor the claim file uses: 1 target converted."""
    if code(currency) == code(target):
        return 1.0
    return convert(1.0, target, year, month, target_currency=currency, rate_lookup=bi_rates.monthly_sell_rate)
