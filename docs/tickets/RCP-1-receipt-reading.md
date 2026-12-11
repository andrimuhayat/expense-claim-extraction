---
key: RCP-1
title: Read receipts with the template lists, the full rules and PDF support
line: feature
ui: false
depends_on: []
files_expected: [app/lists.py, app/api/receipts.py, app/tests/test_lists.py, app/vision.py, app/tests/test_vision.py, app/tests/test_extract.py, app/pdf_pages.py, app/tests/test_pdf.py]
---

## Parts

| Part | Slice |
|---|---|
| A | Serve the template's dropdown lists |
| B | Apply the full extraction rules and parsing |
| C | Read PDF receipts as images |

Build the parts in order. Each part has its own behaviour section and its own acceptance criteria.

## Request

The claim form accepts only the values of its own dropdowns. Give the page one source for them: the 29 categories, the countries of booking, the Chargeable options, the claim description that belongs to each category, the office currencies, and the client and project names from the template's Lists sheet. Every later ticket (extraction, review table, Excel writer) validates against these lists.

The skeleton asks Gemini for five fields. A claim row needs more: a category from the template's list, the claim description that follows from it, the country of booking, the right date for a hotel stay, and remarks a finance reviewer can read in one line. Extend the prompt and the parser so a receipt arrives in the review table ready to accept, and so a bad model answer becomes a clear error.

Airlines, hotels and software vendors send receipts as PDF. Accept a PDF upload wherever an image is accepted today. The model reads the first pages as images, and the claim keeps one picture of those pages so the reviewer and the Receipt tab show what the model saw. A PDF that cannot be opened is refused with advice the user can act on.

The receipt routes live in `app/api/receipts.py`. `pypdfium2` for part C is already pinned in `app/requirements.txt`.

## Behaviour to reproduce

### Part A: Serve the template's dropdown lists

#### Constants (module `app/lists.py`)

`CATEGORIES`, 29 values, in this order. They mirror `Lists!B2:B30` of `template/expense-claim-template.xlsx`. The template cell `B29` reads `Stationery ` with a trailing space; the constant holds `Stationery` with no trailing space. No value has leading or trailing spaces.

```python
CATEGORIES = [
    "Supplies", "Staff Entertainment", "Travel", "Postage", "Receptions",
    "Marketing", "Training", "Telecom", "Software", "Hotel",
    "Printing & Stationery", "Insurance", "Fixed Assets", "Meal",
    "Transportation fee", "Food", "Taxi", "Travel insurance", "E-sim",
    "Flight", "Laptop", "Laptop delivery", "Phone", "Headset",
    "Laptop insurance", "Gift", "Coffee", "Stationery", "Office equipment",
]
```

`COUNTRIES_OF_BOOKING`, 15 values, the data validation of `Expenses!D12:D65`:

```python
COUNTRIES_OF_BOOKING = [
    "United States", "Indonesia", "Malaysia", "Singapore", "Vietnam",
    "Thailand", "Philippines", "India", "Japan", "China", "Hong Kong",
    "Australia", "United Kingdom", "France", "Germany",
]
```

`CHARGEABLE_OPTIONS`, 3 values, equal to the data validation list of `Expenses!L12:L65` in `template/expense-claim-template.xlsx`. A test compares the constant with that list:

```python
CHARGEABLE_OPTIONS = ["Yes to client", "Yes to other entity", "No"]
```

`OFFICE_CURRENCY`:

```python
OFFICE_CURRENCY = {"ID": "IDR", "MY": "MYR", "SG": "SGD"}
```

Claim description per category. Column C of the claim holds a coarse expense type and column H the category:

| Category | Claim description |
|---|---|
| Taxi, Transportation fee, Travel | Transport |
| Meal, Food, Coffee | Meals |
| every other category | the category itself |

```python
def description_for(category: str) -> str
```

#### Endpoints

| Method and path | Response (200, JSON) |
|---|---|
| `GET /api/categories` | the `CATEGORIES` array |
| `GET /api/countries` | the `COUNTRIES_OF_BOOKING` array |
| `GET /api/chargeable-options` | the `CHARGEABLE_OPTIONS` array |
| `GET /api/lists` | object, fields below |

`GET /api/lists` fields:

| Field | Value |
|---|---|
| `clients` | `Lists!D2` downward, each value stripped, empty cells skipped, duplicates dropped, sheet order kept |
| `projects` | `Lists!E2` downward, same rules |
| `validated_by` | `Expenses!C68` of the template, `""` when the cell is empty |
| `office_currency` | `OFFICE_CURRENCY` |
| `descriptions` | object with one key per category: `{category: description_for(category)}` |

Columns D and E are independent lists. A Lists row does not pair a project with its client.

The template is read once per process (cache the result) with openpyxl in read-only mode, and the workbook is closed after the read. The template file is never written.

### Part B: Apply the full extraction rules and parsing

#### Prompt rules
The prompt is one text part sent before the image. It embeds `CATEGORIES` and `COUNTRIES_OF_BOOKING` from part A (their Python list form) and states these rules:

| Rule | Prompt content |
|---|---|
| Output | strict JSON only, no markdown fences, with the keys `vendor` (string), `date` (`YYYY-MM-DD`), `amount` (number), `currency` (3-letter code), `category`, `country_of_booking`, `remarks` (string) |
| Category | one value from the category list, the single closest one; never a new value; always filled, even when other fields are unreadable |
| Meal rule | restaurant meals and food delivery orders are always the category `Meal` |
| Hotel date | for a hotel stay, `date` is the check-in date; when the receipt shows no stay dates, the payment or booking date |
| Country of booking | the receipt's country: the country of the vendor or venue the receipt comes from (its address or where it operates); never the payer's country or the country of the payment currency; one value from the country list, or `null` when none fits |
| Unreadable field | `null` for that field (category excepted) |
| Remarks | one short natural phrase under 80 characters that says what the expense was and names the vendor, for example `KLIA Ekspres train, KL Sentral to KLIA T1` or `Lunch at O'Briens, KLIA airport`; no payment method, card details, tax, VAT, service charges, totals, or receipt, booking or order numbers; only what the receipt shows |

The request to Gemini keeps the skeleton's shape: `POST {GEMINI_BASE_URL}/chat/completions`, `Authorization: Bearer {GEMINI_API_KEY}`, body `{"model": GEMINI_MODEL, "response_format": {"type": "json_object"}, "messages": [{"role": "user", "content": [text part, image parts]}]}`, each image as an `image_url` part holding a `data:<media type>;base64,...` URL. Timeout 60 seconds. For an image file the media type comes from the file name (`mimetypes.guess_type`), default `image/jpeg`.

#### Parsing: `parse_extraction_response(content) -> ExtractedReceipt`

`ExtractedReceipt` fields: `vendor`, `date`, `amount`, `currency`, `category`, `description`, `country_of_booking`, `remarks`, `raw_response`.

1. Strip whitespace. When the text starts with three backticks, strip all backticks from both ends and drop a leading `json`.
2. `json.loads`. A failure raises `ExtractionError("Model response was not valid JSON: <repr of content>")`.
3. `category`: compare case-insensitively, after stripping, with `CATEGORIES`; return the list's spelling. No match raises `InvalidCategory` (a subclass of `ExtractionError`) with the text `Model returned category '<value>', which is not one of the template's fixed values: <CATEGORIES>`.
4. `description` = `description_for(category)` (part A).
5. `country_of_booking`: case-insensitive match with `COUNTRIES_OF_BOOKING`, returned in the list's spelling; `null` or no match gives `None`.
6. `vendor`: stripped; empty gives `None`.
7. `date`, `amount`, `currency`: passed through as given; a missing key gives `None`.
8. `remarks`: the noise filter, then the vendor rule, both below.

Noise filter:

```python
_REMARK_NOISE = re.compile(
    r"\b(card|visa|master ?card|amex|debit|credit|ending|paid|payment|cash|qris|gopay|ovo|grabpay|"
    r"virtual account|tax|vat|ppn|gst|sst|service (fee|charge)|incl|receipt|ref|reference|"
    r"booking (no|number|code|ref)|order (id|no|number)|invoice|transaction)\b|#|\d{6,}",
    re.IGNORECASE,
)
parts = [p.strip() for p in re.split(r";|,(?!\d)", text) if p.strip()]   # "Rp50,000" stays whole
kept = [p for p in parts if not _REMARK_NOISE.search(p)]
result = ", ".join(kept) if kept else text.strip()
```

Vendor rule, applied after the filter. Lower-case both strings and replace `’` with `'` for the comparison. `first_word` is the first run of word characters or apostrophes in the vendor that is at least 3 characters long; when the vendor has none, its first 8 characters.

| Vendor | Remarks after the filter | Result |
|---|---|---|
| present | present and contains `first_word` | remarks unchanged |
| present | present, `first_word` absent | `"<vendor>: <remarks>"` |
| present | empty | the vendor |
| absent | present | remarks unchanged |
| absent | empty | `None` |

#### Endpoint: `POST /api/extract`
The response keeps the skeleton's fields and adds three. Unreadable fields are JSON `null`.

| Field | Source |
|---|---|
| `receipt_id`, `image_url` | as in the skeleton |
| `vendor`, `date`, `amount`, `currency`, `remarks` | parser output |
| `category` | parser output |
| `description` | parser output |
| `country_of_booking` | parser output |

#### Errors

| Case | Status | `detail` |
|---|---|---|
| `GEMINI_API_KEY` unset | 500 | `GEMINI_API_KEY is not set. Add it to app/.env.` |
| Gemini unreachable (connection error) | 422 | `Can't reach Gemini at <GEMINI_BASE_URL>. Check the network connection and press Retry.` |
| Any other request failure, HTTP error status included | 422 | `Gemini could not read the receipt: <error>` |
| Reply fails to parse as JSON | 422 | `Model response was not valid JSON: <repr of content>` |
| Category outside the list | 422 | the `InvalidCategory` text above |

The key check runs before the upload is read or stored. Every `ExtractionError` maps to 422.

### Part C: Read PDF receipts as images

#### Module `app/pdf_pages.py` (pypdfium2 and Pillow)

| Name | Value or behaviour |
|---|---|
| `MAX_PAGES` | `3` |
| `SCALE` | `2.0`, which is 144 dpi (a PDF point is 1/72 inch) |
| `is_pdf(data: bytes) -> bool` | true when `b"%PDF-"` occurs anywhere in the first 1024 bytes |
| `render_pages(data, max_pages=MAX_PAGES, scale=SCALE) -> list[Image]` | pages 1 to `max_pages`, in order, each rendered at `scale` and converted to RGB |
| `stack(pages) -> Image` | one page: that page unchanged; several pages: one RGB image on white, width of the widest page, height the sum of the heights, pages pasted top to bottom at the left edge |
| `png_bytes(image) -> bytes` | PNG, saved with `optimize=True` |
| `PdfError` | subclass of `ValueError` |

Errors raised by `render_pages`:

| Case | `PdfError` text |
|---|---|
| The document fails to open (damaged, password-protected) | `Can't open this PDF: it is damaged or password-protected. Save or screenshot the receipt as an image and upload that.` |
| A page fails to load or to render | the same text |
| The document has 0 pages | `This PDF has no pages.` |

Pages and the document are closed after use, on success and on failure.

#### `POST /api/extract` with a PDF
The endpoint decides by content (`is_pdf` on the uploaded bytes). File name and content type play no part.

1. Render the pages. A `PdfError` returns 422 with the error text as `detail`; nothing is stored and the model is never called.
2. Store only the stacked PNG as `app/uploads/<receipt_id>.png`. The PDF itself is never written to disk.
3. Call the model through `extract_receipt_images`:
   - 1 page: one image, `("image/png", <bytes of the stored PNG>)`.
   - 2 or 3 pages: one `("image/png", png_bytes(page))` per page, in page order.
4. With more than one image, the prompt gains this suffix: ` The <n> images are consecutive pages of this one receipt.` (leading space, `<n>` is the image count). `extract_receipt_images` raises `ExtractionError("No receipt image to read.")` for an empty list.
5. The response gains two fields, present for every upload:

| Field | PDF upload | Image upload |
|---|---|---|
| `rendered_from_pdf` | `true` | `false` |
| `pdf_pages_read` | number of pages rendered (1 to 3) | `null` |

An image upload behaves as before: stored under its own extension (default `.jpg`), sent to the model with its own media type.

#### Stored image
`GET /api/receipts/{receipt_id}/image` serves the stored PNG for a PDF upload with content type `image/png`. The page shows this picture for a PDF receipt (RCP-3 part B), and the Receipt tab embeds it (RCP-5 part B).

### Upload handling and unhandled answers

These rules replace nothing in the skeleton: its `POST /api/extract` already follows them.

- Every uploaded file is accepted. There is no check on file type, file size or an empty file.
- A file that is no PDF is stored as `app/uploads/<receipt_id><suffix>`, where the suffix comes from the uploaded file name and defaults to `.jpg`.
- `GET /api/receipts/{receipt_id}/image` serves the first stored file whose name starts with `<receipt_id>.`; an id that is no UUID finds nothing.
- An answer from the model that is valid JSON but no object, or an object without a `category` key, is not caught: the request ends with status 500. Keep it so; the page shows its fallback text `The server could not read this receipt.` for such a reply.

## Acceptance criteria

**Part A: Serve the template's dropdown lists**

1. `GET /api/categories` returns 200 and an array of 29 strings equal to `CATEGORIES`; item 0 is `"Supplies"`, item 13 is `"Meal"`, item 27 is `"Stationery"` (10 characters), item 28 is `"Office equipment"`.
2. `GET /api/countries` returns the 15 countries in the order above, and `GET /api/chargeable-options` returns the 3 options in the order above.
3. `GET /api/lists` returns `office_currency` equal to `{"ID": "IDR", "MY": "MYR", "SG": "SGD"}`, and `descriptions` has the same 29 keys as `/api/categories` with `descriptions["Taxi"] == "Transport"`, `descriptions["Coffee"] == "Meals"`, `descriptions["Hotel"] == "Hotel"`, `descriptions["Software"] == "Software"`.
4. `GET /api/lists` returns `clients` and `projects` read from the template: each array has no duplicates, and each contains the placeholder name found in `Lists!D2` and `Lists!E2` (the test reads the cells and compares; no name is hard-coded).
5. `make test` passes, and the template file's bytes are unchanged after the test run.

**Part B: Apply the full extraction rules and parsing**

6. `parse_extraction_response('{"vendor": "KLIA Ekspres", "date": "2026-10-22", "amount": 55, "currency": "MYR", "category": "Transportation fee", "remarks": "Airport train, KL Sentral to Terminal 1; paid by card 5540"}')` returns `category == "Transportation fee"`, `description == "Transport"`, `remarks == "KLIA Ekspres: Airport train, KL Sentral to Terminal 1"`.
7. Remarks cases: vendor `Traveloka` with remarks `Traveloka: flights JKT-SIN 5 Oct and SIN-JKT 9 Oct, Rp50,000 service fee incl. PPN, paid Bank Virtual Account, receipt #1234567890123456789` gives `Traveloka: flights JKT-SIN 5 Oct and SIN-JKT 9 Oct`; vendor `Massuro T3I 02` with remarks `Nasi goreng at Massuro, Soekarno-Hatta Terminal 3` stays unchanged; vendor `Fore Coffee`, category `Coffee`, remarks `Iced latte at Fore Coffee; paid BCA` gives remarks `Iced latte at Fore Coffee` and description `Meals`; vendor `O'Briens` with remarks `Lunch at O'Briens, KLIA airport` stays unchanged.
8. Category handling: `"category": "coffee"` with every other field `null` returns `category == "Coffee"` and `vendor`, `date`, `amount`, `currency`, `country_of_booking`, `remarks` all `None`; `"category": "Snacks"` raises `InvalidCategory`; the input `not json at all` raises `ExtractionError`; a reply wrapped in a fenced `json` block parses.
9. Country handling: `"country_of_booking": "malaysia"` returns `"Malaysia"`; `"Brazil"` returns `None`.
10. With the model call stubbed, `POST /api/extract` with a sample image returns 200 and a body that has the keys `category`, `description` and `country_of_booking`; with the stub raising `InvalidCategory`, the endpoint returns 422 and the `detail` names the returned category. The prompt constant contains every one of the 29 categories and the 15 countries.

**Part C: Read PDF receipts as images**

11. A blank 5-page PDF with pages of 200 by 300 points renders to 3 images of 400 by 600 pixels in RGB mode, and `stack` of them is 400 by 1800 pixels. A blank 1-page PDF of 200 by 300 points renders to one 400 by 600 image, and `stack` returns that same image.
12. `render_pages(b"%PDF-1.4 not really a pdf")` raises `PdfError` whose text contains `upload that`. A valid PDF with 40 bytes of junk before its header still passes `is_pdf` and renders.
13. With the model stubbed, `POST /api/extract` with a blank 2-page PDF (200 by 300 points) returns 200, `rendered_from_pdf` true and `pdf_pages_read` 2; the stub received 2 images, both `image/png`; `app/uploads/` holds one file for the receipt, `<receipt_id>.png`, 400 by 1200 pixels; `GET` on the returned `image_url` returns 200 with content type `image/png`.
14. With the model stubbed, `POST /api/extract` with the bytes `%PDF-1.4 broken` returns 422, the `detail` contains `upload that`, and the stub was never called.
15. With the model stubbed, `POST /api/extract` with a JPEG sample returns `rendered_from_pdf` false and `pdf_pages_read` null, the stub received one `image/jpeg` image, and the stored file ends in `.jpg`.

## Out of scope

- The header form that shows clients, projects and Chargeable options (RCP-3 part A).
- The category and country selects in the review table (RCP-3 part B).
- Validation of a claim row against the lists when the file is written (RCP-5 part A, RCP-5 part C).
- Showing the new fields in the page (RCP-3 part B).
- Flags for missing fields (RCP-4 part A).
- The stored picture in the review table and the page's preview of a receipt (RCP-3 part B).
- Embedding the stored PNG in the Receipt sheet (RCP-5 part B).
- Pages after the third: they are never read.
