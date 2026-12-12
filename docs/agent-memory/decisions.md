---
type: memory
topic: decisions
updated: 2026-12-12
sources: [RCPC-2]
---
# Decisions

- Playwright for the live Bank Indonesia fetch in `app/bi_rates.py`: pinned as `playwright==1.66.0` in `app/requirements.txt` and imported only inside `fetch_daily_sell_rates`, so the tests run without it (docs/adr/0002-bank-indonesia-rates-from-the-page-with-a-json-cache.md). Unreviewed: follow it, and flag it again. Assumed in RCPC-2.
- Guard that refuses the Bank Indonesia page fetch in tests: a separate autouse fixture `_no_bank_indonesia` in `app/tests/conftest.py` that fails the test and resets `bi_rates._memory_cache`, with `_offline` and every existing test unchanged. Unreviewed: follow it, and flag it again. Assumed in RCPC-2.
