"""Rate routes: Bank Indonesia's Sell rate of a claim month per currency."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

import bi_rates

router = APIRouter()


@router.get("/api/rates")
def rates(currency: str, year: int, month: int = Query(ge=1, le=12)) -> dict:
    """A plain def: FastAPI runs it in a thread, where Playwright's sync API may run."""
    rule = {"basis": bi_rates.RATE_RULE_TEXT[bi_rates.RATE_RULE], "rule": bi_rates.RATE_RULE}
    if currency.strip().upper() == "IDR":
        return {"currency": "IDR", "year": year, "month": month, "sell_rate_idr": 1.0, "days": None, **rule}
    try:
        code = bi_rates.normalize_currency(currency)
    except bi_rates.UnsupportedCurrency as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        daily = bi_rates.daily_sell_rates(code, year, month)
        sell_rate = bi_rates.apply_rule(daily)
    except Exception as exc:
        raise HTTPException(status_code=502,
                            detail=f"Could not read Bank Indonesia's {currency} rate for {year:04d}-{month:02d}: {exc}") from exc
    return {"currency": code, "year": year, "month": month, "sell_rate_idr": sell_rate, "days": len(daily), **rule}
