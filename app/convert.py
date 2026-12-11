"""Claim month and conversion rules: every receipt converts at the claim month's rate, through IDR."""
from __future__ import annotations

import re
from collections import Counter

_MONTH = re.compile(r"^\d{4}-\d{2}$")


def claim_month(dates: list[str | None]) -> str:
    """The month with the most receipts as "YYYY-MM"; a tie goes to the later month; "" when none is usable."""
    counts = Counter(d[:7] for d in dates if d and _MONTH.match(d[:7]))
    return max(counts, key=lambda month: (counts[month], month)) if counts else ""
