"""Claim conversion rules: the claim month, conversion through IDR, and the rate per target."""
from __future__ import annotations

import re
from collections import Counter

_YEAR_MONTH = re.compile(r"\d{4}-\d{2}")


def claim_month(dates: list[str | None]) -> str:
    """The month with the most receipts as "YYYY-MM", a tie going to the later month; "" when no date is usable."""
    counts = Counter(m for m in ((d or "")[:7] for d in dates) if _YEAR_MONTH.fullmatch(m))
    return max(counts, key=lambda m: (counts[m], m), default="")
