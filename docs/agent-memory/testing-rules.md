---
type: memory
topic: testing-rules
updated: 2026-12-11
sources: [RCPB-2, RCPB-3]
---
# Testing rules

- Test a live-site fetch (Playwright, HTTP scrape) with a fake module that asserts its selector calls and error text; list the untested live run under Needs human. Learned in RCPB-2.
- Write held-out QA tests for `app/static/index.html` text, options or labels built in script against the rendered page in `page_harness.py`, never against the static page source. Learned in RCPB-3.
- For each page action that sets its own status line (Remove, Undo, Accept), add a browser test that runs it while a read is held and expects the reading status after the read settles. Learned in RCPB-3.
