---
type: memory
topic: decisions
updated: 2026-12-12
sources: [RCPC-2, RCPC-1, RCPC-5]
---
# Decisions

- Playwright for the live Bank Indonesia fetch in `app/bi_rates.py`: pinned as `playwright==1.66.0` in `app/requirements.txt` and imported only inside `fetch_daily_sell_rates`, so the tests run without it (docs/adr/0002-bank-indonesia-rates-from-the-page-with-a-json-cache.md). Unreviewed: follow it, and flag it again. Assumed in RCPC-2.
- Guard that refuses the Bank Indonesia page fetch in tests: a separate autouse fixture `_no_bank_indonesia` in `app/tests/conftest.py` that fails the test and resets `bi_rates._memory_cache`, with `_offline` and every existing test unchanged. Unreviewed: follow it, and flag it again. Assumed in RCPC-2.
- Model reply without a `category` key in `parse_extraction_response` (`app/vision.py`): not handled, so `POST /api/extract` answers 500, and `date`, `amount` and `currency` pass through as the model gave them (`"1,250.00"`, `"3 Oct 2026"`, `"myr"`), as the RCP-1 ticket says; the user allowed exactly three edits in `app/tests/test_vision.py` for it, not the skeleton's `None` category and normalised values. Decided by a person in RCPC-1.
- Connection error text of `extract_receipt_images` in `app/vision.py`: `Can't reach Gemini at <base_url> (<ExceptionType>). Check the network connection and press Retry.`, with `test_connection_failure_hides_the_key` unchanged, not the ticket's text without the exception type. Decided by a person in RCPC-1.
- Model reply that is valid JSON but no object (such as `[1, 2]`) in `parse_extraction_response` (`app/vision.py`): the skeleton's `ExtractionError`, so `POST /api/extract` answers 422, not the ticket's 500, and no test changes; shown at the plan gate and not overridden. Unreviewed: follow it, and flag it again. Assumed in RCPC-1.
- Scope of a user-allowed edit to an existing test's expected values (`test_parse_turns_bad_values_into_none` in `app/tests/test_vision.py`): it also covers the input change that keeps the test green, here `"category": "Coffee"`, and no other line. Unreviewed: follow it, and flag it again. Assumed in RCPC-1.
- Claim file name from `POST /api/claims` and `POST /api/claim` (`claim_file_name` in `app/api/claims.py`) when `employee_name` holds `/` or `\`: both become `-`, like spaces, so the file stays in `app/outputs/`; not the ticket's spaces-only rule, and no 422. Unreviewed: follow it, and flag it again. Assumed in RCPC-5.
