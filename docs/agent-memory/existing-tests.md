---
type: memory
topic: existing-tests
updated: 2026-12-13
sources: [RCPC-1, RCPC-3, RCPC-4]
---
# Existing tests

- Before the plan gate, check every rule in the ticket's "Behaviour to reproduce" against the existing tests in `app/tests/`, and ask about each conflicting test with its exact proposed edit. Learned in RCPC-1 and RCPC-4.
- Check each new page flag rule against `MODEL_REPLY` in `app/tests/page/conftest.py`: it reads every page-test file as one 2026-10-05 MYR 12.50 receipt, so a near-match duplicate rule flags rows 02 onward. Learned in RCPC-3 and RCPC-4.
- Give each file of a new multi-file page test its own date, amount or currency, unless it tests duplicates, so later review-table rules never regroup its rows. Learned in RCPC-4.
