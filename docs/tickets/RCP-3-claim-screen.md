---
key: RCP-3
title: Build the claim screen: header and review table
line: feature
ui: true
depends_on: [RCP-1, RCP-2]
files_expected: [app/static/index.html]
---

## Parts

| Part | Slice |
|---|---|
| A | Add the claim header form |
| B | Build the receipt review table |

Build the parts in order. Each part has its own behaviour section and its own acceptance criteria. The flags and the rate slip follow in RCP-4.

## Request

Some facts are the same for the whole claim: who files it, from which office, in which currency the money comes back, and which client and project the trip belongs to. Ask for them once, in a header that stays above the receipts, so no row repeats them. The sign-off names also live here.

An employee drops a month of receipts at once and must check each one before it reaches the claim file. Replace the skeleton's plain table with a review table: every receipt joins it as soon as it is read, the fields the model got wrong are edited in place, and rows that need attention sit in their own group on top. The file can be downloaded once every row is checked.

## Behaviour to reproduce

### Part A: Add the claim header form

#### Header, first row: claim details

| Control | id | Type | Rules |
|---|---|---|---|
| Page heading | | `h1` | `Expense Claim` |
| Employee | `employee_name` | text input | placeholder `Your full name`, `autocomplete="name"`, empty at load |
| Office | `office` | select | options `SG`, `MY`, `ID` in this order; `ID` selected at load |
| Reimburse in | `payout_currency` | select | 15 options in this order: `SGD, IDR, MYR, USD, EUR, GBP, AUD, JPY, CNY, HKD, KRW, PHP, THB, VND, AED` |
| Download | `downloadBtn` | button | label element `downloadLabel` with the text `Download claim`; disabled; wired in part B and RCP-4 part C |

"Reimburse in" rules:
- At load it holds the office's currency from `office_currency` of `GET /api/lists`: ID gives IDR, MY gives MYR, SG gives SGD. Before the lists arrive the page uses the same built-in map.
- A change of Office sets it to that office's currency, replacing a manual choice.
- The user may pick any of the 15 options afterwards. The choice holds until the next change of Office.
- Claim amounts stay in SGD whatever this field holds. The field decides cell D3 of the file and the second total line on the slip.

#### Header, second row: "Same on every receipt"
A group labelled `Same on every receipt`. Each value applies to every receipt of the claim.

| Control | id | Type | Rules |
|---|---|---|---|
| Client | `client` | text input with a datalist | free text; suggestions are `clients` from `GET /api/lists`; placeholder `Client name` |
| Project | `project` | text input with a datalist | free text; suggestions are `projects` from `GET /api/lists`; placeholder `Project name` |
| Project code | `project_code` | text input | free text, typed by the user, `spellcheck="false"`; placeholder `Project code` |
| Chargeable? | `chargeable` | select | first option `Not set` with an empty value, then the 3 values of `GET /api/chargeable-options` |
| Which entity | `chargeable_other_entity` | text input | placeholder `Entity name`; its wrapper (`otherWrap`) is hidden unless Chargeable? holds the second of the three served values, the "other entity" value |

Client and Project suggestions are independent lists. A typed value outside the suggestions is valid. `autocomplete="off"` on Client, Project, Project code and Which entity.

#### Sign-off panel
A collapsed `details` element (`claimPanel`) at the top of the work area, with the summary `Sign-off` followed by a status text (`claimSummary`).

| Field | id | Rules |
|---|---|---|
| Validated by | `validated_by` | filled with `validated_by` from `GET /api/lists` when the field is empty at load |
| Business Director or Leader | `business_director` | empty at load |
| Director | `director` | empty at load |

Status text, updated on every input:

| Business Director or Leader | Director | Text |
|---|---|---|
| empty | empty | `Business Director and Director not set` |
| empty | filled | `Business Director not set` |
| filled | empty | `Director not set` |
| filled | filled | `approvers set` |

#### Loading the lists
At load the page requests `/api/categories`, `/api/chargeable-options`, `/api/countries` and `/api/lists` in parallel. When any of them fails, the status line (a `role="status"` element with the id `status`) shows `Couldn't load the template lists. Is the app server still running?` in its error style.

#### Values kept in the page only
Nothing in the header is saved between page loads. The header values travel to the server only in the download request (RCP-4 part C).

### Part B: Build the receipt review table

#### Adding and reading receipts
- A drop zone (`drop`) holds a file input (`fileInput`, `multiple`, `accept="image/*,.pdf"`). Files arrive by drop or by the picker. Title `Add receipts`, text `Drop the month's photos or PDFs here, or choose them all at once. Each one is read in about 8 seconds and joins the table below.`, button text `Choose files`.
- Each file enters a reading queue (`queue`, an ordered list, hidden when empty). Two files are read at a time (`READERS = 2`); each read is one `POST /api/extract`.
- The page computes the SHA-256 of each file's bytes in the browser (hex string) and keeps it with the receipt for the duplicate check (RCP-4 part A).
- Capacity: `MAX_ROWS = 54`. Receipts in the table plus files in the queue never exceed 54. Extra files are left out, and the status line shows `The claim template holds 54 receipts; N file(s) left out.` in its error style (`1 file`, `2 files`).
- The drop zone stays usable while receipts are read.

Queue entry states:

| State | Label | Controls |
|---|---|---|
| waiting | `waiting` | none |
| reading | `reading…` | none |
| failed | `couldn't read` | `Retry` (back to waiting) and `Remove` (leaves the queue); the entry's tooltip holds the error `detail` |

Status line (`status`) while reading:

| Situation | Text |
|---|---|
| Files waiting or reading | `Reading N receipt(s)… about 8 seconds each, 2 at a time. Each one joins the table once read.` with a progress indicator |
| None reading, some failed | `N receipt(s) couldn't be read: <detail of the first failure>` in the error style |
| The queue has emptied after reading | `All N receipt(s) read.` followed, when rows sit under "Needs a look", by ` K needs a look at the top of the table.` (`need` for K above 1), and, when R rows are ready to accept, by ` Check them against their photos, then accept R unflagged.` (`the rest` in place of `them` when K is above 0) |

#### A receipt joins the table
On a 200 from `/api/extract` the receipt leaves the queue and becomes the last row:

| Row value | From the response |
|---|---|
| date | `date`, or empty |
| description | `description`, else `vendor`, else empty |
| country | `country_of_booking`, or none |
| currency | `currency`, trimmed, upper-cased, `RM` turned into `MYR` |
| amount | `amount` as a number; missing or `null` gives no amount |
| category | `category`, or empty |
| remarks | `remarks`, or empty |
| vendor | `vendor`, or none (used in labels and on the slip, RCP-4 part B) |
| picture | the local file; for a response with `rendered_from_pdf` true, the `image_url` of the stored PNG |

A new row starts unchecked. Before the first receipt, an empty state shows the heading `Nothing on the claim yet` and the text `Add every receipt for the claim at once. Each one lands in a table with its date, country, category and amount. Rows that need you sit at the top; the rest take one click to accept.` With one or more receipts, the empty state hides and the table section (`sheet`, heading `Receipts`) shows.

#### Columns

| Column | Cell | Rules |
|---|---|---|
| No. | text | position in the claim, two digits (`01`, `02`); renumbered after a removal |
| Photo | thumbnail button | opens and closes the detail row; `aria-expanded` follows; tooltip (`title`) `Photo, description and remarks` |
| Date | `input type="date"` | the receipt date |
| Country | select | `Not set` (empty value), then the 15 countries of `/api/countries` |
| Category | select | `Pick a category` (empty value), then the 29 categories of `/api/categories`; the flag line sits under it (RCP-4 part A) |
| Currency | text input, 3 characters | upper-cased as typed; `RM` stored as `MYR` |
| Amount | text input, `inputmode="decimal"` | parsed and formatted as below |
| In SGD | read-only | the converted amount, states below |
| Checked | checkbox or Accept button, plus a remove button | see "Groups and checking" |

Each control carries an `aria-label` with its column and the row number, for example `Date, No. 3`.

Category change: when the description is empty or still equals the default description of the previous category, it becomes the default of the new category (`descriptions` of `/api/lists`). A description the user typed is kept.

Amount parsing:

| Typed | Parsed |
|---|---|
| `1.234,56` (both separators, comma last) | 1234.56 |
| `1,234.56` (both separators, dot last) | 1234.56 |
| `12,5` or `12,50` (digits, comma, 1 or 2 digits) | 12.5 |
| `44,000` (any other comma) | 44000 |
| spaces | removed |
| empty | no amount |

Amount formatting: on arrival and when the field loses focus with a positive amount, the value is shown with 2 decimals, or as a whole number for `IDR`, `JPY`, `KRW` and `VND`.

#### Claim month and the "In SGD" cell
- The page recomputes the claim month on every change with the rule of RCP-2 part B: the most common receipt month, ties to the later one.
- Every row converts at the claim month's rates.
- The page keeps one entry per currency and month and requests `GET /api/rates?currency=<code>&year=<y>&month=<m>` once per entry. IDR needs no request: its rate is 1.
- Converted amount = `amount * rate(currency) / rate(SGD)`. A row in SGD shows its own amount with no request.

| State | Condition | Cell text |
|---|---|---|
| incomplete | no usable month, currency outside `^[A-Z]{3}$`, or no amount | `–` |
| pending | a needed rate is still loading | `rate…` |
| error | a needed rate request failed | `no rate` |
| ok | both rates known | the amount with 2 decimals and thousands separators, for example `17.31` |

The line under the heading (`sheetMeta`) reads `N receipt(s) dated <months>. Claim month <Mon YYYY>, from most of the receipts: the form's Month and the Bank Indonesia rates for every amount.` Months of one year read `Sep and Oct 2026`; three read `Aug, Sep and Oct 2026`. The second sentence is absent while no row has a date.

#### Detail row
A click on the photo opens a row under the receipt, spanning all 9 columns:
- the picture, with a link `Open full size` (new tab);
- `Claim description`, a text input;
- `Remarks`, a textarea of 3 rows;
- `File: <file name>`;
- a `Close` button that closes the row and returns focus to the photo button.

Several detail rows can be open at once.

#### Groups and checking
The table has two groups. The group headers are `Needs a look · N` with the hint `Fix what is red, compare possible duplicates, then accept.` and `No issues found · N` with the hint `X of N checked`. The first header shows when the group has rows. The second shows when both groups have rows.

- A row with a flag belongs under "Needs a look". The flag rules arrive in RCP-4 part A. This ticket provides the mechanism: one function returns the list of flags of a row, and it returns an empty list until RCP-4 part A. Until then every row sits in the unflagged group.
- Within a group, rows keep claim order (No.).
- A row in the unflagged group has a checkbox. It is disabled while the row's "In SGD" state is other than ok.
- `Accept N unflagged` (`acceptAllBtn`) counts the rows that are unchecked, have no flag and are converted. It is hidden when N is 0. A click checks those rows, and the status line reads `Accepted N receipt(s).` followed by ` Every receipt is checked; download when ready.` or ` K still need a look at the top of the table.` (`needs` for 1).
- Editing a row never unchecks it.

#### Removing a receipt
Each row has a remove button (label `Remove No. N, <name>`, tooltip `Remove`). Removal renumbers the later rows. The status line reads `Removed No. N, <name>.`, plus ` Later receipts moved up.` when rows followed it, with an `Undo` button. Undo puts the last removed receipt back at its position and the status reads `Restored No. N, <name>.` One removal can be undone. `<name>` is the vendor, else the description, else the file name.

#### Download button state
A row is done when it is checked, converted and free of the problems RCP-4 part A defines. `open` is the number of rows that are still to do.

| Situation, first match wins | Button | Label |
|---|---|---|
| No receipts | disabled | `Download claim` |
| Files waiting or reading | disabled | `Reading receipts…` |
| Failed files left in the queue | disabled | `N unread: retry or remove` |
| `open` above 0 | disabled | `N to check` |
| Every row done | enabled | `Download · N receipt(s)` |

### Further page behaviour (applies to part B)

**Focus after an action**

| Action | Focus moves to |
|---|---|
| "Accept N unflagged" | the "Receipts" heading while any row is still unchecked, else the Download button |
| Remove | the Remove button of the row now at that position, else of the row before it, else the file input |
| Undo | the Remove button of the restored row |
| Close in a detail row | that row's photo button |

**Touched rows**

- A row counts as touched once the user edits one of its fields or ticks or unticks its checkbox.

**Reading**

- A receipt that has been read waits until the template lists have loaded before it joins the table.
- When the server answers with an error that carries no `detail`, the queue entry shows `The server could not read this receipt.`
- A file whose name ends in `.pdf` but which the server did not render as a PDF keeps a document icon in the table, and its detail row previews it in an `<object type="application/pdf">` with `aria-label` `Receipt <name>`. Every other receipt previews as an `<img>` with alt text `Receipt photo: <name>`.

**Table summary line** (`sheetMeta`)

- Text: `<N receipts>[ dated <span>].[ Claim month <Month YYYY>, from most of the receipts: the form's Month and the Bank Indonesia rates for every amount.]`
- ` dated <span>` is left out when no receipt has a date. The span names each month once and prints the year for every month when the receipts cover more than one year.
- The claim-month sentence is left out when no claim month can be derived.

**Labels for assistive technology** (N is the row number, `<name>` the receipt's name)

| Control | `aria-label` |
|---|---|
| photo button | `Photo and remarks, No. N, <name>` |
| date | `Date, No. N` |
| country | `Country of booking, No. N` |
| category | `Category, No. N` |
| currency | `Currency, No. N` |
| amount | `Amount, No. N` |
| remove button | `Remove No. N, <name>` |
| checkbox | `Checked, No. N, <name>` |
| queue Retry and Remove | `Retry <file name>`, `Remove <file name>` |

## Acceptance criteria

**Part A: Add the claim header form**

1. On page load (`make run`), Office shows `ID` and "Reimburse in" shows `IDR`. Choosing Office `MY` sets "Reimburse in" to `MYR`; choosing `SG` sets it to `SGD`. After a manual choice of `USD`, choosing Office `ID` sets it to `IDR`.
2. The "Reimburse in" select has the 15 options in the listed order; the Chargeable? select has 4 options, `Not set` first, then the 3 values served by `/api/chargeable-options`.
3. "Which entity" is hidden at load, visible after Chargeable? is set to its third option in the select (the "other entity" value), and hidden again after `Yes to client` or `No`.
4. The Client and Project inputs offer the names served by `/api/lists` as suggestions and accept a typed name that is absent from them, for example `Client B` and `Project B`.
5. The Sign-off status reads `Business Director and Director not set` at load, `Director not set` after `Sam Lee` is typed in Business Director or Leader, and `approvers set` after `Jo Lim` is typed in Director.

**Part B: Build the receipt review table**

6. With the model stubbed to return `{"vendor": "Shop", "date": "2026-10-05", "amount": 12.5, "currency": "MYR", "category": "Meal", "description": "Meals", "country_of_booking": "Malaysia", "remarks": "Lunch at Shop"}`, choosing 3 sample images adds 3 rows numbered `01` to `03`, each with date 2026-10-05, country Malaysia, category Meal, currency MYR, amount `12.50` and "In SGD" `3.94` (`12.5 * 4488.46 / 14257.56`); the line under the heading names `Claim month Oct 2026`.
7. Typing `1.250,00` in an Amount cell of an MYR row shows "In SGD" `393.52`; typing `12,5` shows `3.94`; changing the currency to `IDR` and the amount to `44,000` shows `3.09`; clearing the date of every row shows `–`.
8. Changing a row's category from Meal to Taxi changes its claim description from `Meals` to `Transport`; after the description is typed as `Team dinner`, a change of category leaves `Team dinner` in place.
9. With 3 unchecked converted rows, the button reads `Accept 3 unflagged` and Download is disabled with the label `3 to check`; after a click on the button it disappears, the group hint reads `3 of 3 checked` when the group header shows, and Download is enabled with the label `Download · 3 receipts`.
10. Removing row 2 of 3 renumbers the last row to `02` and shows `Removed No. 2, Shop. Later receipts moved up.` with `Undo`; Undo restores the row at position 2. Choosing 60 files adds 54 to the queue and reports `The claim template holds 54 receipts; 6 files left out.`

## Out of scope

- Sending the header values and the missing-name check at download (RCP-4 part C).
- Writing the header cells and the sign-off block to the file (RCP-5 part A).
- The header's colours, sticky behaviour and responsive layout (RCP-6).
- The download request (RCP-4 part C).
- Colours, type, column widths, motion and responsive layout (RCP-6).
- Server-side validation of the claim request (RCP-5 part C).
- The flag rules, the possible-duplicate check and the Accept flow under "Needs a look" (RCP-4 part A).
- The rate slip (RCP-4 part B).
