---
key: RCP-5
title: Write the Excel claim file and its claim endpoints
line: feature
ui: false
depends_on: [RCP-1, RCP-2]
files_expected: [app/xlsx_writer.py, app/tests/test_xlsx_writer.py, app/tests/test_receipt_tab.py, app/api/claims.py, app/api/receipts.py, app/tests/test_claims_api.py]
---

## Parts

| Part | Slice |
|---|---|
| A | Write the claim to the Expenses sheet |
| B | Embed receipt images in the Receipt sheet |
| C | Build the claim file through the endpoints |

Build the parts in order. Each part has its own behaviour section and its own acceptance criteria.

## Request

The product of the tool is one Excel file in the company's claim template, ready to sign. Build the writer that copies the blank template and fills the Expenses sheet: the header cells, the rate table, one row per receipt with a formula for the SGD amount, and the sign-off names. The client variant sheet gets the same rows plus the amount in the reimbursement currency. Only the template's own dropdown values, layout and formulas reach the file.

Finance wants the proof next to the claim. The template's Receipt sheet has a numbered list for it, and cell D6 of the claim already says the receipts are in that tab. Place each receipt's picture beside its number, sized to its cell, so the approver scrolls one sheet and sees receipt No. 7 next to the number 7.

Once every receipt is checked, one click must turn the review into the claim file. Add the endpoint that takes the whole claim and returns the Excel file, and the single-receipt variant of it. The request body below is the contract: the page's Download action (RCP-4 part C) sends exactly that, so this ticket and the page tickets run side by side. A request the server cannot honour gets a message that says what to fix.

## Behaviour to reproduce

### Part A: Write the claim to the Expenses sheet

#### Data types

```python
@dataclass
class Claim:
    employee_name: str
    office: str                       # "SG", "MY" or "ID"
    receipt_date: date
    description: str
    actual_currency: str
    amount_actual: float
    category: str
    target_currency: str = "SGD"
    country_of_booking: str | None = None
    client: str | None = None
    project: str | None = None
    project_code: str | None = None
    chargeable: str | None = None
    chargeable_other_entity: str | None = None
    remarks: str | None = None

@dataclass
class ClaimHeader:
    employee_name: str
    office: str
    claim_year: int
    claim_month: int
    target_currency: str = "SGD"
    payout_currency: str | None = None
    validated_by: str | None = None
    business_director: str | None = None
    director: str | None = None
```

Validation at construction:

| Case | Error |
|---|---|
| `Claim.category` outside `CATEGORIES` | `ValueError("'<category>' is not one of the template's fixed categories: <CATEGORIES>")` |
| `Claim.chargeable` set and outside `CHARGEABLE_OPTIONS` | `ValueError("'<value>' is not one of the template's fixed Chargeable? values: <CHARGEABLE_OPTIONS>")` |
| `ClaimHeader.claim_month` outside 1 to 12 | `ValueError("claim month must be 1-12, got <n>")` |

`ClaimHeader` normalizes on construction with `code()` from RCP-2 part B (strip, upper-case, `RM` to `MYR`): `target_currency = code(target_currency)`; `payout_currency = code(payout_currency or OFFICE_CURRENCY.get(office, target_currency))`. An ID office with no payout currency is reimbursed in IDR.

`ClaimHeader.from_first_claim(claim)` takes employee, office and target currency from the claim, and year and month from its receipt date.

#### Entry points

```python
write_claims(template_path, output_path, items: list[tuple[Claim, image_path]], header: ClaimHeader | None = None) -> Path
write_claim(template_path, output_path, claim, receipt_image_path, header=None) -> Path   # one-row wrapper
```

| Case | Error |
|---|---|
| empty `items` | `ValueError("write_claims needs at least one (Claim, receipt_image_path) item")` |
| more than 54 items | `ValueError("<n> claims exceed the template's data range (rows 12-65, 54 max)")` |
| more than 8 currencies in the rate table | `ValueError("<n> currencies need rates, but the template's rate table (H2:I9) holds 8.")` |

`header` defaults to `ClaimHeader.from_first_claim(items[0][0])`. The writer copies the template file to `output_path`, opens the copy with openpyxl, fills it and saves it. The template file is never modified. The sheet order stays `Expenses`, `Expenses_for_Glints`, `Receipt`, `Lists`; the Lists sheet is untouched and no sheet is added.

#### Steps on `Expenses` and on `Expenses_for_Glints`
Both sheets get steps 1 to 3. When the workbook has no `Expenses_for_Glints` sheet, the writer fills `Expenses` only.

1. Clear rows 12 to 65: every cell from column A to the sheet's last column is set to empty.
2. Header cells:

| Cell | Value |
|---|---|
| D2 | employee name |
| D3 | payout currency (the "Currency of the claims") |
| D4 | the claim month's English name, `January` to `December` |
| D5 | office |
| D6 | `In 'Receipt' tab` |

3. Sign-off block:

| Cell | Rule |
|---|---|
| C68 | `validated_by` of `None` keeps the template's value; an empty string empties the cell; any other value is written |
| B75 | `business_director`, written when non-empty |
| D75 | `director`, written when non-empty |

#### Rate table, `Expenses!H2:I9`
- Clear H1 and H2:I9 first.
- Order of currencies: the target currency (SGD), then the payout currency, then the receipts' currencies (each through `code()`) in alphabetical order; a currency appears once.
- Row by row from row 2: `H` holds the code; `I` holds the integer `1` for the target currency and `rate_per_target(currency, target, claim_year, claim_month)` for the others (RCP-2 part B): units of that currency per 1 SGD at the claim month's highest Sell rate.
- The `I` cells hold plain numbers at full precision. Their number format is `#,##0.0000`, so they display four decimals.
- Rows below the last currency stay empty. A claim in SGD only, reimbursed in SGD, writes `H2 = "SGD"`, `I2 = 1` and makes no Bank Indonesia lookup.
- The file has no extra rates sheet and no label in H1.

#### Labels

| Cell | Value |
|---|---|
| `Expenses!G11` | `Amount in <target>`, for example `Amount in SGD` |
| `Expenses!G67` | `Total <target>` |
| `Expenses_for_Glints!G11` | `Amount in <target>` |
| `Expenses_for_Glints!H11` | `Amount in <payout>` |
| `Expenses_for_Glints!G67` | `Total <target>` |
| `Expenses_for_Glints!H67` | `Total <payout>` |

The template's total formulas in row 66 stay as they are.

#### Data rows, `Expenses` rows 12 to 65
Item `i` (from 0) goes to row `12 + i`, in the order given.

| Column | Header in row 11 | Value |
|---|---|---|
| A | No. | `i + 1` (integer) |
| B | Date | the receipt date (a date value) |
| C | Claim Description | description |
| D | Country of booking | country, or empty |
| E | Actual Currency | `code(actual_currency)`; `RM` is written as `MYR` |
| F | Amount in Actual Currency | amount |
| G | Amount in SGD | the formula below |
| H | Category | category |
| I | Client | client |
| J | Project | project |
| K | Project code | project code |
| L | Chargeable? | chargeable |
| M | If chargeable to other entity | other-entity name |
| N | Remarks | remarks |

G-column formula, row 12 shown; the row number changes per row:

```
=IF(E12="","",F12/INDEX($I$2:$I$9,MATCH(E12,$H$2:$H$9,0)))
```

Every row converts through the one rate table of the claim month, whatever its own date.

#### Data rows, `Expenses_for_Glints`
Columns A to F hold the same values as on `Expenses`.

| Column | Value |
|---|---|
| G | `=IF(E12="","",F12/INDEX(Expenses!$I$2:$I$9,MATCH(E12,Expenses!$H$2:$H$9,0)))` |
| H | `=IF(G12="","",G12*INDEX(Expenses!$I$2:$I$9,MATCH("<payout>",Expenses!$H$2:$H$9,0)))` |
| I | client |
| J | client |
| K | project |
| L | project code |
| M | chargeable |
| N | other-entity name |
| O | remarks |

#### Column widths
After the rows are written, the free-text columns widen to fit their longest value in rows 12 to 65: `needed = min(longest length + 2, 120)`. A column is set to `needed` only when that exceeds its current width (8.43 when the template sets none). No column gets narrower. Columns: `Expenses` I, J, K, M, N; `Expenses_for_Glints` I, J, K, L, N, O.

#### Capacity and file name
The template holds 54 receipt rows (12 to 65). The writer saves to the path it is given. The endpoints of part C choose the name: `<employee name with spaces as hyphens>-<YYYY-MM>-<N>receipts.xlsx` for a whole claim.

#### Receipt images
`items` carries each receipt's image path. This ticket leaves the Receipt sheet as the template has it. part B embeds the images.

### Part B: Embed receipt images in the Receipt sheet

#### Layout of the Receipt sheet (from the template)

| Cell or range | Content |
|---|---|
| A10, B10 | the headers `No.` and `Receipts` |
| A11:A64 | the numbers 1 to 54 |
| B11:B64 | one empty cell per receipt |
| Row height, rows 11 to 64 | 408.75 points |
| Column B width | 114.67 |

#### Rules in `write_claims`
1. Remove every image the Receipt sheet already holds (the pilot template holds none; the rule keeps a reused template clean).
2. Item `i` (from 0) sits on `Expenses` row `12 + i` and on Receipt row `11 + i`: receipt No. 1 is anchored at `B11`, No. 2 at `B12`, No. 54 at `B64`.
3. Each image is the stored upload of the receipt: the photo as uploaded, or the stacked PNG of a PDF receipt (RCP-1 part C). It is loaded with openpyxl's `Image` and anchored at the top-left corner of its cell.
4. Before it is added, the image is scaled to fit inside its cell with the aspect ratio kept:

```python
def _fit_image_to_cell(img, ws, row, column, margin=0.92):
    row_height_pt   = ws.row_dimensions[row].height or 15.0
    col_width_units = ws.column_dimensions[column].width or 8.43
    max_height_px = row_height_pt * (96 / 72) * margin
    max_width_px  = (col_width_units * 7 + 5) * margin
    scale = min(max_width_px / img.width, max_height_px / img.height, 1.0)
    img.width  = int(img.width * scale)
    img.height = int(img.height * scale)
```

- For the template's cell this gives a box of 743.07 by 501.40 pixels.
- A small image is never enlarged (`scale` is capped at 1.0).
- The numbers in column A, the row heights and the column widths stay as the template has them.

5. A file that openpyxl cannot load as an image raises its error; part C turns it into a response.

### Part C: Build the claim file through the endpoints

The claim routes go in `app/api/claims.py`, which the skeleton includes with no route yet. The stored image lookup below also changes the image route in `app/api/receipts.py`.

#### Stored image lookup
Both endpoints find a receipt's stored upload by its `receipt_id`:
- The id must match `[A-Za-z0-9-]{1,64}` in full. Any other id finds nothing, so path and wildcard characters never reach the file system.
- The file is the first match, in sorted order, of `app/uploads/<receipt_id>.*`.

`GET /api/receipts/{receipt_id}/image` uses the same lookup and answers 404 with `No stored image for this receipt; upload it again.` when nothing is found.

#### `POST /api/claims`: the whole claim
Request body (JSON):

| Field | Type | Required | Notes |
|---|---|---|---|
| `employee_name` | string | yes | |
| `office` | string | yes | `SG`, `MY` or `ID` |
| `claim_month` | string | yes | `YYYY-MM`: the form's Month and the rate month of every row |
| `target_currency` | string | no | default `SGD` |
| `payout_currency` | string or null | no | default: the office's currency |
| `validated_by` | string or null | no | |
| `business_director` | string or null | no | |
| `director` | string or null | no | |
| `items` | array | yes | one object per receipt, in claim order |

Item fields:

| Field | Type | Required |
|---|---|---|
| `receipt_id` | string | yes |
| `receipt_date` | string, `YYYY-MM-DD` | yes |
| `description` | string | yes |
| `actual_currency` | string | yes |
| `amount_actual` | number | yes |
| `category` | string | yes |
| `country_of_booking`, `client`, `project`, `project_code`, `chargeable`, `chargeable_other_entity`, `remarks` | string or null | no |

Checks, in this order. The first failure answers.

| # | Case | Status | `detail` |
|---|---|---|---|
| 1 | a required field is missing or has the wrong type | 422 | the framework's validation error |
| 2 | `items` is empty | 422 | `At least one receipt is required.` |
| 3 | `claim_month` does not split on `-` into two integers, or the month is outside 1 to 12 | 422 | `claim_month must be YYYY-MM: <error>` |
| 4 | per item, in order: no stored image | 404 | `Receipt image not found for <receipt_id>; upload it again.` |
| 5 | per item: `receipt_date` fails `%Y-%m-%d` | 422 | `date must be YYYY-MM-DD` |
| 6 | per item: category or chargeable outside the template's lists | 422 | the `ValueError` text of part A |
| 7 | the writer fails for any reason (more than 54 items, more than 8 currencies, a currency without a Bank Indonesia rate, a rate that cannot be read, an unreadable image) | 500 | `Could not build the claim file: <error>` |

For one item, check 4 runs before checks 5 and 6.

On success:
- The server builds a `ClaimHeader` from the request (year and month from `claim_month`) and one `Claim` per item, each with the request's `employee_name`, `office` and `target_currency`, and calls `write_claims` with the template `template/expense-claim-template.xlsx`.
- The file is saved in `app/outputs/` (created at start-up) under the name `<employee_name with each space replaced by a hyphen>-<claim_month>-<N>receipts.xlsx`, for example `Alex-Tan-2026-10-2receipts.xlsx`.
- Response: 200, content type `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`, sent as a download with that file name in `Content-Disposition`.

#### `POST /api/claim`: one receipt
Request body: the item fields above plus `employee_name` (required), `office` (required) and `target_currency` (default `SGD`), all at the top level. Checks 4, 5 and 6 apply with the same texts, and a writer failure gives the same 500. The header comes from the claim itself: its month is the receipt's month, and the payout currency is the office's currency. The file name is `<employee_name with hyphens>-<YYYY-MM of the receipt date>-<first 8 characters of receipt_id>.xlsx`. Same content type and download response.

## Acceptance criteria

**Part A: Write the claim to the Expenses sheet**

1. A claim for `Alex Tan`, office `ID`, header month 2026-09, with two items (2026-09-30, `Transport`, MYR 55.0, category `Taxi`, client `Client A`, project `Project A`, code `PRJ-0001`, chargeable `Yes to client`, remarks `KLIA Ekspres: single trip`; and 2026-10-02, `Meals`, IDR 44000, category `Coffee`) writes on both data sheets `D2..D6 == ["Alex Tan", "IDR", "September", "ID", "In 'Receipt' tab"]`; `Expenses!A12:A13 == [1, 2]`, `C12 == "Transport"`, `E12 == "MYR"`, `F12 == 55.0`, `H12 == "Taxi"`, `I12 == "Client A"`, `K12 == "PRJ-0001"`, `L12 == "Yes to client"`, `N12 == "KLIA Ekspres: single trip"`, and `G12 == '=IF(E12="","",F12/INDEX($I$2:$I$9,MATCH(E12,$H$2:$H$9,0)))'`.
2. For the same claim, from the committed rate cache, `Expenses!H2:I4` reads `SGD 1`, `IDR 14143.4`, `MYR 3.187898814` (equal to `14143.4 / 4436.59`), each `I` cell is a number with the format `#,##0.0000`, H5:I9 and H1 are empty, `G11 == "Amount in SGD"`, `G67 == "Total SGD"`, and every rate lookup used year 2026 and month 9.
3. For the same claim, `Expenses_for_Glints` rows 12 and 13 match `Expenses` in columns A to F, `I12 == J12 == "Client A"`, `K12 == "Project A"`, `L12 == "PRJ-0001"`, `M12 == "Yes to client"`, `O12 == Expenses!N12`, `H12 == '=IF(G12="","",G12*INDEX(Expenses!$I$2:$I$9,MATCH("IDR",Expenses!$H$2:$H$9,0)))'`, `H11 == "Amount in IDR"` and `H67 == "Total IDR"`. With `validated_by="Sam Lee"`, `business_director="Jo Lim"`, `director="Kim Park"` in the header, `C68`, `B75` and `D75` hold those names on both sheets.
4. No cell in rows 14 to 65 of either data sheet holds a value; the workbook's sheet names are `["Expenses", "Expenses_for_Glints", "Receipt", "Lists"]`; the template file's bytes are unchanged. A one-item SGD claim for office `SG` writes `I2 == 1`, leaves `H3` empty and calls no rate lookup (the lookup is replaced by a function that fails the test).
5. Errors and widths: `Claim(..., category="Not A Real Category")` and `Claim(..., chargeable="Maybe")` raise `ValueError`, and each of the 3 Chargeable options is accepted; `write_claims(template, path, [])` raises `ValueError`; 55 items raise `ValueError`. With an 82-character remark, `Expenses` column N and `Expenses_for_Glints` column O are at least 82 wide, and a column whose longest value plus 2 is below its template width keeps that width.

**Part B: Embed receipt images in the Receipt sheet**

6. A 3-item claim written with a 960 by 1280 pixel JPEG for each item has 3 images on the Receipt sheet after reload, anchored at column B (index 1) and at the 0-based rows 10, 11 and 12.
7. For that claim, each saved image's anchor extent, converted with 9525 EMU per pixel, is 376 by 501 pixels: narrower than 960, and within the row height of 545 pixels.
8. `_fit_image_to_cell` on a 50 by 50 image, in a sheet with row height 400 and column width 100, leaves the image at 50 by 50.
9. A 1-item claim has 1 image on the Receipt sheet; `Receipt!A11` still holds 1 and `Receipt!A64` still holds 54; the template file holds no image before and after the run.

**Part C: Build the claim file through the endpoints**

10. `POST /api/claims` with 3 items whose images are in `app/uploads/` (SGD, category `Coffee`, descriptions `Item 0` to `Item 2`, `claim_month` `2026-09`) returns 200 with the xlsx content type; the returned workbook has `Expenses!A12:A14 == [1, 2, 3]`, `C12:C14 == ["Item 0", "Item 1", "Item 2"]` and 3 images on the Receipt sheet; with `employee_name` `Alex Tan` the `Content-Disposition` names `Alex-Tan-2026-09-3receipts.xlsx`.
11. Validation: an empty `items` array gives 422; `claim_month` `September` gives 422; an item with `receipt_id` `not-uploaded-1` gives 404 with `not-uploaded-1` in the `detail`; an item with `receipt_id` `*` gives 404 while a file sits in `app/uploads/`; with a stored image, `receipt_date` `not-a-date` gives 422 and category `Not A Real Category` gives 422.
12. `POST /api/claim` with an unknown `receipt_id` gives 404; with a stored image, office `ID`, date 2026-09-01, SGD 1.0 and category `Coffee` it gives 200 and a workbook with `Expenses!D4 == "September"`, `D3 == "IDR"` and 1 image on the Receipt sheet. `GET /api/receipts/<id>/image` gives 404 for the ids `*`, `a[b]` and a string of 65 letters.

## Out of scope

- Reading rates (RCP-2 part A) and the conversion functions (RCP-2 part B).
- A manual rate for INR: a claim with an INR receipt fails with `bi_rates.UnsupportedCurrency`, and the page blocks such a claim earlier (RCP-4 part A).
- Rendering a PDF to the stored PNG (RCP-1 part C).
- Resizing rows to the picture, image compression and more than one image per receipt.
- The rule that enables the Download button (RCP-3 part B, RCP-4 part A), and the Download action in the page (RCP-4 part C).
- Keeping a claim between page loads, and removing old files from `app/uploads/` and `app/outputs/`.
- Sending the claim to any HR or finance system.
