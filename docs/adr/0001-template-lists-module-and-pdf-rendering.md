# 0001. Template lists module and PDF receipts rendered with pypdfium2

## Status
accepted 2026-12-11

## Context
The claim template accepts only its own dropdown values, and later tickets (review table, Excel writer)
must validate against the same lists. Receipts from airlines, hotels and software vendors arrive as PDF,
but the Gemini call takes images only. The app is a flat FastAPI app in `app/`.

## Decision
- `app/lists.py` is the single source for categories, countries of booking, Chargeable options, office
  currencies, the category-to-description map, and the client and project names read from the template's
  Lists sheet (read-only, once per process). `vision.py` and `main.py` import it; no other module
  duplicates these values.
- `app/pdf_pages.py` renders the first 3 pages of a PDF at 144 dpi with pypdfium2 and Pillow. The app
  detects a PDF by content, sends each page to the model as PNG, and stores only the stacked PNG; the PDF
  is never written to disk.

Rejected: PyMuPDF, because its AGPL licence is a burden that pypdfium2 (Apache-2.0/BSD-3) avoids.

## Consequences
- New pinned dependency `pypdfium2` (bundled PDFium binary, Apache-2.0/BSD-3). PDFium is not thread-safe,
  so rendering is serialised by a lock.
- Pages after the third are never read.
- A change to the template's lists requires a matching change in `app/lists.py` and its tests.
