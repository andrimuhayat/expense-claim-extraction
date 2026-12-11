---
key: RCP-4
title: Flag receipts that need a look, print the rate slip and download the claim
line: feature
ui: true
depends_on: [RCP-2, RCP-3, RCP-5]
files_expected: [app/static/index.html]
---

## Parts

| Part | Slice |
|---|---|
| A | Flag receipts that need a look |
| B | Print the claim on the rate slip |
| C | Download the whole claim |

Build the parts in order. Each part has its own behaviour section and its own acceptance criteria. The header form and the review table come from RCP-3.

## Request

The reviewer's time should go to the receipts that have a problem. Mark each such row, say what is wrong in a few words, and collect those rows in the "Needs a look" group above the rest. A row with a blocking problem cannot be accepted, so a claim file never carries a missing amount, a missing rate or an unnoticed duplicate.

The employee and the approver both ask the same question about a claim: which rate produced this total. Show the answer beside the table as a slip that reads like a till receipt: one line per receipt, the Bank Indonesia rate of each currency for the claim month, the total in SGD, and the same total in the currency the employee is paid back in. The total on the slip must equal the total in the downloaded file.

Once every receipt is checked, one click must turn the review into the claim file: the Download action sends the whole claim to the claim endpoint of RCP-5 and saves the file it returns.

## Behaviour to reproduce

### Part A: Flag receipts that need a look

#### Flag rules
The flags of a row are computed on every render, in this order. A blocking flag stops the row from being accepted. A "look" flag asks for a decision.

| # | Condition | Kind | Marks field | Flag text |
|---|---|---|---|---|
| 1 | the date has no year and month | block | Date | `Date missing` |
| 2 | the category is empty | block | Category | `Pick a category` |
| 3 | the currency, after trimming, upper-casing and `RM` to `MYR`, fails `^[A-Z]{3}$` | block | Currency | `Currency missing` |
| 4 | the amount is absent, zero or negative | block | Amount | `Amount missing` |
| 5 | the claim description is empty or whitespace | block | Claim description | `Description missing: open the photo` |
| 6 | the row's conversion state is error (a needed Bank Indonesia rate request failed) | block, rate flag | Currency | `No Bank Indonesia rate for <CODE>` |
| 7 | no country of booking | look | | `Country not set` |
| 8 | possible duplicate of an earlier row | look | | `Same photo as No. N` or `Same date and amount as No. N` |

An INR receipt triggers rule 6: `/api/rates` answers 422 for INR, so its conversion state is error. Such a row blocks the download until the user removes it or corrects its currency. The page has no manual rate field.

#### Possible duplicate
A row is compared with the rows above it only, so the earlier receipt of a pair carries no flag.

| Check, in this order | Match | Flag text |
|---|---|---|
| Same file | the SHA-256 of the file equals that of an earlier row; the first such row wins | `Same photo as No. N` |
| Near match | the row has a date, and an earlier row has the same date, the same currency (after `RM` to `MYR`) and an amount within 0.005 | `Same date and amount as No. N` |

A row the user has confirmed as separate (see "How a flag clears") is never compared again.

#### How the flags show
- The flag line sits under the category select: every flag text of the row joined with ` · `. Its style depends on the row: blocking when any flag blocks, look otherwise.
- Date, Category, Currency and Amount get `aria-invalid="true"` while their blocking flag is present. The Claim description field in the detail row is marked invalid while rule 5 holds.
- With a duplicate flag, the detail row shows a box above the description:

| Part | Same file | Near match |
|---|---|---|
| Heading | `Same photo as No. N` | `Looks like No. N` |
| Text | `This exact file is already on the claim. Remove it unless you meant to claim it twice.` | `Same date, currency and amount as a receipt already on the claim. Compare the photos and decide.` |
| Other receipt | its picture and `No. N · <name> · <date> · <CODE> <amount>` | same |
| Buttons | `Duplicate, remove this one` and `Not a duplicate, keep both` | same |

#### Which group a row is in
- On arrival, a row with one or more flags goes under "Needs a look"; a row with none goes to the unflagged group.
- Later, a row in the unflagged group moves up when it gains a blocking flag, or when it gains any flag while it is unchecked and the user has never edited it.
- A row never moves while the keyboard focus is inside it. It moves once focus leaves the row.
- A row under "Needs a look" shows an Accept button in place of the checkbox. The button is disabled while the row has a blocking flag or its "In SGD" state is other than ok. Its text is `Keep both` when the duplicate flag is the row's only flag, `Accept` otherwise.
- Accept checks the row, confirms it as separate from its possible duplicate, and moves it to the unflagged group. The status line reads `No. N accepted.` Focus moves to the next row under "Needs a look".
- Fixing the fields of a row removes its flag texts, and the row stays under "Needs a look" until the user accepts it.
- One exception: a row that moved up only because of rate flags (rule 6), and that the user has never edited, returns to the unflagged group by itself when the rate arrives and no flag is left.

#### How a flag clears

| Flag | Clears when |
|---|---|
| Date, category, currency, amount, description | the field holds a valid value |
| No Bank Indonesia rate | the rate arrives after `Try again` on the slip (part B), or the currency is changed to one with a rate; for INR the receipt is removed |
| Country not set | a country is chosen; Accept is also allowed with the flag in place |
| Possible duplicate | `Not a duplicate, keep both` (status: `Kept No. N as a separate receipt.`), Accept or `Keep both`, ticking the row's checkbox, or `Duplicate, remove this one`, which removes the row; a removal of the earlier receipt clears it too |

#### Effect on checking and download
- A row counts as done when it is checked, has no blocking flag, has no open duplicate flag and is converted. A "Country not set" flag does not stop a checked row from being done.
- In the unflagged group the checkbox is disabled while the row has a blocking flag or is unconverted, and it shows unticked while a blocking or duplicate flag is present.
- `Accept N unflagged` skips every row that has any flag, "Country not set" included.
- Download stays disabled while any row is not done (labels in RCP-3 part B).

### Part B: Print the claim on the rate slip

The slip is an `aside` beside the work area. It is print only: editing and removal happen in the table. It re-renders on every change of a row, the header or a rate.

#### Heading

| Element | id | Text |
|---|---|---|
| Title | `slipMonth` | `CLAIM` while no claim month exists; otherwise `CLAIM · <MON YYYY>` in upper case, for example `CLAIM · OCT 2026` |
| Sub-line | `slipWho` | `<EMPLOYEE NAME IN UPPER CASE> · <OFFICE> OFFICE`; the name reads `EMPLOYEE` while the field is empty, for example `EMPLOYEE · ID OFFICE` or `ALEX TAN · SG OFFICE` |

#### Receipt lines (`lines`, an ordered list)
One line per receipt, in claim order:

| Part | Content |
|---|---|
| Number | two digits, `01` |
| Thumbnail | the receipt's picture |
| Description | the vendor, else the claim description, else the file name; under it `<DD.MM> · <category>`, with `no date` and `no category` as fallbacks, for example `05.10 · Meal` |
| Value | the converted amount in SGD with 2 decimals; `rate…` while pending; `no rate` on error; `–` when incomplete |
| Under the value | `<CODE> <original amount>`, 2 decimals, or whole numbers for IDR, JPY, KRW and VND; `???` when the currency is missing, `–` when the amount is missing |
| Error reason | on error only: `No Bank Indonesia rate. Remove it or convert by hand.` |

Each line carries its state (`ok`, `pending`, `error`, `incomplete`) as a data attribute for styling. With no receipts the list is empty and the text `No receipts yet. Each one prints here with its converted amount once it is read.` shows.

#### Rates block
Section header `BI KURS TRANSAKSI · SELL MAX`, a definition list (`rates`), and the note `Highest daily BI Sell rate in the claim month, for every receipt, cross-rated through IDR.`

Which rows appear: for every receipt with a usable claim month and a 3-letter currency, the set {SGD, the receipt's currency, the "Reimburse in" currency}, each for the claim month. A receipt in SGD on a claim reimbursed in SGD adds nothing. Rows are unique per currency and month and sorted with SGD first, then by currency code. With no rows the block shows `Rates appear here once a receipt needs converting.`

Each row has the term `<CODE> <Mon YYYY>`, for example `MYR Oct 2026`, and a value:

| Row | Main text | Small text |
|---|---|---|
| Loading | `reading Bank Indonesia…` | `first lookup of a month: about 10 s` |
| Failed | the error `detail` from `/api/rates` | a `Try again` button, absent when the status was 422 (unsupported currency); the button drops the cached entry and requests the rate again |
| IDR | `base currency` | `10,000 IDR = <10000 / rate(SGD), 4 decimals> SGD` |
| SGD | `<rate, 2 decimals> IDR` | `per 1 SGD · max of <days> days` |
| Any other currency | `<rate, 2 decimals> IDR` | `max of <days> days · 1 <CODE> = <rate / rate(SGD), 4 decimals> SGD` |

`<days>` is the `days` field of `/api/rates`. Numbers use the `en-US` format with thousands separators.

#### Totals

| Element | id | Content |
|---|---|---|
| Total label | `totalCur` | `TOTAL SGD` |
| Total figure | `total` | the sum of the unrounded converted amounts of every receipt in state ok, shown with 2 decimals |
| Table header copy | `sheetTotal` | the same figure, in the table section's header as `TOTAL SGD <figure>` |
| Reimbursed line | `payTotal`, `payLabel`, `payValue` | `REIMBURSED IN <CODE>` and the total in that currency |
| Note | `totalNote` | see below |

- The total is the sum of unrounded values, so it equals the Total cell of the downloaded file, which sums the unrounded row formulas (RCP-5 part A).
- Reimbursed line: hidden when the "Reimburse in" currency is SGD, when there are no receipts, or when no claim month exists. Value = `total * rate(SGD) / rate(payout)` at the claim month, with `rate(IDR) = 1`; 2 decimals, or a whole number for IDR, JPY, KRW and VND; `rate…` while a rate is loading.

Note text, first match wins:

| Situation | Text | Style |
|---|---|---|
| E receipts in state error | `Excludes E receipt(s) without a Bank Indonesia rate.` | error |
| I receipts incomplete | `Excludes I receipt(s) missing a date, currency or amount.` | error |
| P conversions pending | `Waiting for P conversion(s).` | normal |
| Receipts present, K rows not done | `N receipt(s) · K still to check` | normal |
| Receipts present, all done | `N receipt(s) · all checked · ready to download` | normal |
| No receipts | empty | normal |

### Further page behaviour (applies to parts A and B)

**Focus after an action**

| Action | Focus moves to |
|---|---|
| Accept on a row | the next row in "Needs a look": its Accept button, or when that button is disabled the row's first field with `aria-invalid="true"`, or else its photo button. With no such row: the "Accept N unflagged" button when it is shown, else the "Receipts" heading |
| "Keep" in the duplicate box | that row's description field |

**Touched rows**

- A row counts as touched once the user edits one of its fields or ticks or unticks its checkbox.
- A touched row no longer moves up to "Needs a look" when it later gains a flag that does not block; a blocking flag still moves it.

**Rate slip**

- In the row of the base currency (the target, SGD) the small text reads `10,000 IDR = <rate to four decimals> SGD` once the SGD rate has loaded and is one blank space until then.

**Labels for assistive technology** (N is the row number, `<name>` the receipt's name)

| Control | `aria-label` |
|---|---|
| accept button | `<button text>, No. N` |

### Part C: Download the whole claim

The page sends the whole claim to `POST /api/claims` (RCP-5 part C) with the request body that ticket defines.

The Download button is enabled by the rule of RCP-3 part B. A click runs these steps:

1. Employee name empty: mark the field `aria-invalid="true"`, focus it, show `Add your name in the header before downloading.` in the error style, and stop. Typing in the field removes the mark.
2. No claim month: show `Add the receipt dates first: the claim month comes from them.` in the error style, and stop.
3. Set the button busy (`aria-busy="true"`, disabled, label `Building claim…`) and show `Building the claim file for N receipt(s)…` with the progress indicator.
4. `POST /api/claims` with:

| Request field | Page value |
|---|---|
| `employee_name` | Employee, trimmed |
| `office` | Office |
| `claim_month` | the claim month computed by the page |
| `target_currency` | `SGD` |
| `payout_currency` | "Reimburse in" |
| `validated_by` | Validated by, trimmed (an empty string when blank) |
| `business_director`, `director` | trimmed, `null` when blank |
| `items[]` | every row in claim order: `receipt_id`, `receipt_date`, `description` (trimmed), `country_of_booking`, `actual_currency` (`RM` as `MYR`), `amount_actual`, `category`, `remarks` (trimmed, `null` when blank) |
| on every item | `client`, `project`, `project_code`, `chargeable` from the header, trimmed, `null` when blank; `chargeable_other_entity` only when Chargeable? holds the "other entity" option, otherwise `null` |

5. On 200: save the response as a file under the name from `Content-Disposition` (fallback `claim.xlsx`) and show `Downloaded <file name>. The claim stays here if you need to change something and download again.` The rows stay in the table.
6. On any other status: show `Couldn't build the claim file: <detail>` in the error style (the status text when `detail` is not a string).
7. In both cases the button leaves the busy state and returns to the label of RCP-3 part B.

## Acceptance criteria

**Part A: Flag receipts that need a look**

1. With the model stubbed to return `date`, `amount` and `currency` as `null` and category `Coffee`, the receipt arrives under `Needs a look · 1`, its flag line reads `Date missing · Currency missing · Amount missing · Country not set`, the three fields carry `aria-invalid="true"`, and its Accept button is disabled. After the user enters 2026-10-05, `MYR`, `12.50` and Malaysia, the flag line is empty, the row is still under "Needs a look", Accept is enabled, and one click moves the row to the unflagged group as checked.
2. A receipt read as INR 500.00 dated 2026-10-05 shows `no rate` in "In SGD" and the flag `No Bank Indonesia rate for INR`; its Accept button is disabled and Download is disabled. Removing the receipt, with every other row checked, enables Download.
3. Uploading the same image file twice flags the second row with `Same photo as No. 1` and leaves the first row unflagged; the second row's button reads `Keep both` when the duplicate is its only flag. Two different files read as 2026-10-05, MYR, 12.50 flag the second with `Same date and amount as No. 1`.
4. On a duplicate row, `Not a duplicate, keep both` clears the flag and shows `Kept No. 2 as a separate receipt.`; `Duplicate, remove this one` removes the row and leaves the first receipt in place.
5. A receipt with every field read and no country arrives under "Needs a look" with `Country not set`; `Accept 1 unflagged` never counts it; Accept on the row is enabled and moves it to the unflagged group with the flag text still shown.

**Part B: Print the claim on the rate slip**

6. Office ID, "Reimburse in" IDR, two checked receipts dated 2026-10-05: MYR 55.00 and IDR 44,000. The slip shows the lines `17.31` over `MYR 55.00` and `3.09` over `IDR 44,000`, `TOTAL SGD` `20.40`, `REIMBURSED IN IDR` `290,865`, and the note `2 receipts · all checked · ready to download`.
7. For the same claim the rates block lists three rows in this order: `SGD Oct 2026` with `14,257.56 IDR` and `per 1 SGD · max of 22 days`; `IDR Oct 2026` with `base currency` and `10,000 IDR = 0.7014 SGD`; `MYR Oct 2026` with `4,488.46 IDR` and `max of 22 days · 1 MYR = 0.3148 SGD`.
8. Changing "Reimburse in" to SGD hides the reimbursed line; the `IDR Oct 2026` row stays because one receipt is in IDR. A claim of one SGD receipt reimbursed in SGD shows `Rates appear here once a receipt needs converting.`
9. Adding an INR receipt shows a red line value `no rate` with `No Bank Indonesia rate. Remove it or convert by hand.`, an `INR Oct 2026` row with the server's message and no `Try again`, and the note `Excludes 1 receipt without a Bank Indonesia rate.`; the total stays `20.40`.
10. With the employee `Alex Tan` and office `SG`, the heading reads `CLAIM · OCT 2026` and `ALEX TAN · SG OFFICE`. The table section's header shows the same `TOTAL SGD 20.40` as the slip.

**Part C: Download the whole claim**

11. In the page, with two checked receipts dated 2026-10-05 (MYR 55.00 and IDR 44,000), office `ID` and an empty Employee field, a click on Download shows `Add your name in the header before downloading.` and sends no request. With `Alex Tan` typed, a click downloads `Alex-Tan-2026-10-2receipts.xlsx` and the status line reads `Downloaded Alex-Tan-2026-10-2receipts.xlsx. The claim stays here if you need to change something and download again.`
12. The file of criterion 11, opened in a spreadsheet program, shows `Expenses!G66` as 20.40, equal to `TOTAL SGD` on the slip, and `Expenses_for_Glints!H66` as 290,865.30; its `D3` is `IDR` and `D4` is `October`.

## Out of scope

- The header form, the reading queue, the review table and its columns (RCP-3).
- Colours, type, column widths, motion and responsive layout (RCP-6).
- The red and ink styles of the flag line and invalid fields (RCP-6).
- Reading the rates and the `/api/rates` endpoint (RCP-2 part A).
- The conversion rule (RCP-2 part B) and the table's "In SGD" column (RCP-3 part B).
- The rate table inside the Excel file (RCP-5 part A), building the file and the `/api/claims` endpoint (RCP-5).
- The slip's paper look, the torn foot, the red total, the sticky position and the line animation (RCP-6).
