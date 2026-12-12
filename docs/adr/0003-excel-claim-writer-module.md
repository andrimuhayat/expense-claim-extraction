# 0003. Excel claim file written by a flat openpyxl writer module

## Status
accepted 2026-12-11

## Context
The app's product is one Excel claim file in the company template (`template/expense-claim-template.xlsx`):
the Expenses and Expenses_for_Glints sheets filled, receipt pictures on the Receipt sheet. The page builds
the claim in the browser and needs one request that returns the file. The app is a flat FastAPI app in `app/`.

## Decision
- `app/xlsx_writer.py` is the single writer of claim files. It holds `Claim`, `ClaimHeader`, `write_claims`
  and `write_claim`, imports only the standard library, `openpyxl`, `lists` and `convert`, and never imports
  `main` or FastAPI. It copies the template, never modifies it, adds no sheet, and writes converted amounts
  as Excel formulas over the rate table `Expenses!H2:I9`; Python does no arithmetic on amounts.
- `app/main.py` validates requests with pydantic models, maps `ValueError` from building `Claim` or
  `ClaimHeader` to 422 and any writer failure to 500, and saves the file in `app/outputs/` (created at
  start-up, git-ignored) via `POST /api/claims` and `POST /api/claim`. Each build writes a temporary file
  that replaces the named file only on success, and the response sends the bytes that request built.
- The 500 detail is `Could not build the claim file: <error>` with the error's text (capacity, Bank
  Indonesia rate), except for `OSError`, including Pillow's unreadable-image error, whose text can hold a
  server path: only its type is sent. The cause is logged with its stacktrace.
- Request bounds, so a huge body cannot tie up the app: a claim body over 8 MiB (`Content-Length`) gets 413
  `The claim request is too large.` before it is read; more than 100 items or a text field over 1000
  characters gets the framework's 422 (check 1). The item bound stays above the template's 54 rows, so 55
  to 100 items still reach the writer and get its 500 (check 7).
- A stored upload is found only by an id matching `[A-Za-z0-9-]{1,64}` in full, in all routes.

Rejected: generating the workbook from scratch, because only the template's own dropdowns, layout and
formulas may reach the file.

## Consequences
- No new dependency: `openpyxl` and `pillow` were already pinned.
- Capacity is the template's: 54 receipts and 8 rate-table currencies; more fails with 500.
- Files in `app/outputs/` and `app/uploads/` are never removed by the app.
- Amounts stay binary floats, as ADR 0002 records.
