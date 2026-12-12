# 0004. Page tests run the app in-process and drive the installed Google Chrome

## Status
accepted 2026-12-13

## Context
From RCP-3 on, most of the app's behaviour lives in the page: the claim header, the reading queue, the review table, the SGD conversion, the Accept flow and the Download state. Those rules need tests that run in a browser. `make test` must stay offline and use synthetic data only (AGENTS.md). Playwright is already pinned in `app/requirements.txt` for the Bank Indonesia fetch (ADR 0002), and the machine that runs the app already has Google Chrome for that fetch. The repository has no JavaScript toolchain.

## Decision
- Tests in `app/tests/page/` start the real FastAPI app with uvicorn in a thread of the test process, listening on `127.0.0.1` on a free port.
- They drive the installed Google Chrome, headless, through the pinned Playwright: `chromium.launch(channel="chrome", headless=True)` from `playwright.sync_api`.
- Only three things are stubbed in-process: the model (`vision.extract_receipt_images`), the clock (`bi_rates.today`) and the template's client and project lists (`lists.template_lists`). Rates come from the committed cache of ADR 0002. A test that needs a pending or failed request holds or fails that one request in the browser with `page.route`.
- A module-scoped guard keeps the server thread offline for the whole module, beyond each test's own patches.
- The page's claim-month rule is checked against `convert.claim_month`, so the page and the server keep one rule.
- When Chrome cannot start, the tests fail with a message that names Chrome. They are never skipped.
- Rejected: pytest-playwright, because it is a new dependency. Rejected: `playwright install`, because it downloads a browser. Rejected: serving the page through `page.route` only, because it skips the real routes and loses the `127.0.0.1` secure context that `crypto.subtle` needs. Rejected: a JavaScript test runner, because it adds a toolchain.

## Consequences
- `make test` needs Google Chrome on the machine, and the suite runs longer.
- The page tests exercise the real routes, the real rate cache and the real page script together.
- The page script stays one classic inline script, so its functions are page globals that tests can call with `page.evaluate`. Later tickets keep those names as their seams.
