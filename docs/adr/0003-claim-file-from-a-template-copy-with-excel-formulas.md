# 0003. The claim file is a filled copy of the template, with Excel formulas for the amounts

## Status
accepted 2026-12-13

## Context
The product of the app is one Excel claim file in the company's template, ready to sign (ticket RCP-5). The template's dropdowns, styles, layout and total formulas must reach the file, and the template itself must stay unchanged (docs/adr/0001-template-lists-and-pdf-page-images.md). Finance wants each receipt's picture next to its number on the Receipt sheet. Every receipt converts at the claim month's Bank Indonesia rate (docs/adr/0002-bank-indonesia-rates-from-the-page-with-a-json-cache.md), and an approver must be able to check the conversion by hand. The page (RCP-4 part C) sends the whole claim as JSON and saves the file it gets back. The app is flat Python modules under app/ with routes in app/api/. openpyxl and Pillow are already pinned. The code standard (mode report) applies to new code in a repository that predates it.

## Decision
1. `app/xlsx_writer.py` is the one module that writes claim files. It copies the template to the output path, fills the copy with openpyxl and saves it. It never saves to the template path. It imports `lists` and `convert`, and no route module.
2. Amounts in the file are Excel formulas over one rate table in `Expenses!H2:I9`. Column G divides each receipt amount by its currency's units per 1 SGD. The client sheet's column H multiplies that by the payout currency's units. The app writes the published rates at full precision, formatted `#,##0.0000`, and computes no converted amount itself. The template's number formats round the amounts for display. The writer's one rate lookup is the module-level `xlsx_writer.rate_per_target`, which calls `convert.rate_per_target` at call time.
3. Receipt images are the stored uploads. Each one is scaled to fit inside its Receipt cell with its aspect ratio kept, and anchored one per row from B11. The writer first removes any image the sheet already holds through openpyxl's `_images` list, the only way openpyxl offers.
4. `app/api/receipts.py` owns the stored-image lookup `find_stored_image`. An id must match `[A-Za-z0-9-]{1,64}` in full, and the file is the first sorted match of `<id>.*` in `UPLOADS_DIR`. The image route and `app/api/claims.py` both use it, so `api.claims` imports `api.receipts`.
5. `POST /api/claims` and `POST /api/claim` are plain `def` routes, so a Bank Indonesia fetch can run in them. They validate in two phases. First come the request checks, which answer 422 or 404 with the ticket's texts. Then comes the writer, and any failure in it answers 500. Claim files are saved in `app/outputs/`, which is git-ignored and created at import, and sent back as a download. The file name turns spaces, `/` and `\` in the employee name into `-`, so a name can never place the file outside `app/outputs/`.
6. Code standard. The writer's own validation raises `xlsx_writer.InvalidClaim`, a `ValueError` subclass. As in ADR 0002, amounts and rates stay `float`, the routes stay under `/api/` (with the singular `/api/claim` the ticket names), and errors use FastAPI's `detail`. There is no problem+json, no `contracts/` entry and no structured logging. This matches the rest of the repository and the ticket's criteria.
7. Rejected: computing SGD amounts in Python and writing plain values, because the approver must see and re-check the conversion in the sheet. Rejected: building the workbook from scratch, because the template's validations, styles and sign-off layout must reach the file unchanged.

## Consequences
- The file opens with live formulas. A corrected rate cell recomputes every row and both totals. openpyxl stores no cached results, so a reader that only reads cached values (such as openpyxl with `data_only=True`) sees G and H empty until a spreadsheet app recalculates the file.
- openpyxl saves every number with 16 significant digits (`"%.16g"`). A rate read back from the file therefore matches the computed one to 16 digits, one more than Excel calculates with.
- No rounding rule lives in code. Moving to `Decimal` would change `bi_rates`, `convert` and the writer together.
- The writer depends on fixed template positions: rows 12 to 65, `H2:I9`, `C68`, `B75`, `D75` and Receipt rows 11 to 64. A template change that moves them needs a code change. Capacity is 54 receipts and 8 currencies.
- Clearing images relies on a private openpyxl attribute, so an openpyxl upgrade must re-run the Receipt tab tests.
- `app/outputs/` grows with every download. Cleaning it up is out of scope for RCP-5.
