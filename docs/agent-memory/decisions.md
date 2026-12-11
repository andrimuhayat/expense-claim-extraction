---
type: memory
topic: decisions
updated: 2026-12-11
sources: [RCPB-1, RCPB-3, RCPB-4]
---
# Decisions

- Skeleton tests in `app/tests/` that contradict a ticket's stated behaviour (for example `test_vision.py` parse and error-text asserts, `test_main.py::test_page_loads` element ids): the ticket wins; change only the conflicting asserts, keep every other test, list each change with its ticket line in the PR. Decided by a person in RCPB-3; assumed in RCPB-1; applied in RCPB-4.
- Browser tests in `app/tests/` when no Chromium can launch: they skip; the coder runs the suite with `-rs` and confirms 0 browser skips, and QA checks the ui criteria in the browser. Decided by a person in RCPB-3.
