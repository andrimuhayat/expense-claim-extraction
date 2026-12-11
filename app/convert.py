"""Conversion rules: the claim month, the cross-rate through IDR, the rate table value.

Every receipt of a claim converts at the claim month's Bank Indonesia Sell rate
(bi_rates.monthly_sell_rate), so the total can be re-checked by hand.
"""
from __future__ import annotations

import re
from collections import Counter

import bi_rates

DEFAULT_TARGET_CURRENCY = "SGD"
_MONTH = re.compile(r"^\d{4}-\d{2}$")


def claim_month(dates: list[str | None]) -> str:
    """The month with the most receipts as "YYYY-MM"; a tie goes to the later month.

    The page applies the same rule (RCP-3 part B); this is its tested reference.
    """
    counts = Counter(d[:7] for d in dates if d and _MONTH.match(d[:7]))
    if not counts:
        return ""
    return max(counts, key=lambda month: (counts[month], month))


def convert(amount, source_currency, year, month,
            target_currency=DEFAULT_TARGET_CURRENCY,
            rate_lookup=bi_rates.monthly_sell_rate) -> float:
    """The amount in the target currency, unrounded, crossed through IDR."""
    if source_currency.upper() == "IDR":
        amount_in_idr = amount
    else:
        amount_in_idr = amount * rate_lookup(bi_rates.normalize_currency(source_currency), year, month)
    if target_currency.upper() == "IDR":
        return amount_in_idr
    return amount_in_idr / rate_lookup(bi_rates.normalize_currency(target_currency), year, month)


def code(currency) -> str:
    if currency is None:
        return ""
    upper = currency.strip().upper()
    return bi_rates.ALIASES.get(upper, upper)


def _bi(currency, year, month) -> float:
    if code(currency) == "IDR":
        return 1.0
    return bi_rates.monthly_sell_rate(code(currency), year, month)


def rate_per_target(currency, target, year, month) -> float:
    """Units of `currency` per 1 unit of `target`: the divisor the claim file uses."""
    if code(currency) == code(target):
        return 1.0
    return _bi(target, year, month) / _bi(currency, year, month)
