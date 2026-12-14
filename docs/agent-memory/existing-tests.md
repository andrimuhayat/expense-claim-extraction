---
type: memory
topic: existing-tests
updated: 2026-12-14
sources: [RCPC-1, RCPC-3, RCPC-4, RCPC-6]
---
# Existing tests

- Before the plan gate, check each planned rule against the tests in `app/tests/` and the main checkout's `.agent-out/<KEY>/acceptance.test.py` files, and ask about each conflict with its exact proposed edit. Learned in RCPC-1, RCPC-4 and RCPC-6.
- Check each new page flag rule against `MODEL_REPLY` in `app/tests/page/conftest.py`: it reads every page-test file as one 2026-10-05 MYR 12.50 receipt, so a near-match duplicate rule flags rows 02 onward. Learned in RCPC-3 and RCPC-4.
- Give each file of a new multi-file page test its own date, amount or currency, unless it tests duplicates, so later review-table rules never regroup its rows. Learned in RCPC-4.
- In a held-out page fixture, abort every request off the app's address and give `page.goto` 15000 ms or more, so later stories' links and a loaded machine never fail it. Learned in RCPC-6.
