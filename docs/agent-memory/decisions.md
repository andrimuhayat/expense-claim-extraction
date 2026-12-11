---
type: memory
topic: decisions
updated: 2026-12-11
sources: [RCPAS-2, RCPAS-3, RCPAS-4, RCPAS-5]
---
# Decisions

- Number type for rates and converted amounts in `app/bi_rates.py` and `app/convert.py`: unrounded floats, not the code standard's decimal type (docs/adr/0002-bank-indonesia-rates-and-conversion.md). Unreviewed: follow it, and flag it again. Assumed in RCPAS-2.
- Automated test for the Playwright page fetch `bi_rates.fetch_daily_sell_rates`: none; tests stub the fetch and the PR asks the user for one manual check with `make run` (docs/adr/0002-bank-indonesia-rates-and-conversion.md). Unreviewed: follow it, and flag it again. Assumed in RCPAS-2.
- Id of the file input in `app/static/index.html`: `files`, as `app/tests/test_main.py::test_page_loads` asserts, not the ticket's `fileInput`; the user chose this at the RCPAS-3 plan gate over editing the test. Unreviewed: follow it, and flag it again. Assumed in RCPAS-3.
- Held-out acceptance test that fails on its own regex while the page tests and the browser check prove the behaviour: the QA write worker corrects that test, the page code stays. Unreviewed: follow it, and flag it again. Assumed in RCPAS-3.
- Page-test files a `ui: true` story needs that its `files_expected` left out (a new `app/tests/page/test_<feature>.py`, a new command in `app/tests/page/browser_worker.py`): add them to `files_expected`, changing no existing command or test. Decided by a person in RCPAS-4.
- Fonts of the claim page `app/static/index.html` (Roboto, Roboto Mono): latin-subset WOFF2 embedded as `data:` URIs with the licence texts in `docs/licenses/`, not a Google Fonts link, so `app/tests/page/test_page_harness.py::test_a_request_off_the_loopback_address_is_blocked` stays unchanged (docs/adr/0005-embedded-fonts-and-viewport-test-commands.md). Decided by a person in RCPAS-5.
- Slip error line colour pinned by `app/tests/page/test_rate_slip.py:199`: the user allowed changing that one value from `rgb(179, 38, 30)` to the ticket's `--red` `rgb(200, 32, 47)`, nothing else in the test, not a second red in the CSS. Decided by a person in RCPAS-5.
- Proof that the claim page's behaviour holds under `prefers-reduced-motion: reduce`: the unchanged page suite at default motion plus one reduced-motion flow test, not a rerun of the whole page suite under reduced motion. Decided by a person in RCPAS-5.
- Story PR merged by the user on GitHub while its gate round still runs: it counts as the merge answer when the merged head is the gated head and the round passes in full; no Orca merge gate opens, and the round's unfixed minor findings go to the retro. Unreviewed: follow it, and flag it again. Assumed in RCPAS-5.
