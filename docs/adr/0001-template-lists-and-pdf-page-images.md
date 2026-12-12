# 0001 Template lists module and PDF receipts read as page images

## Status
accepted 2026-12-13

## Context
The claim form accepts only the values of its own dropdowns, and the extraction, review table and Excel writer (RCP-1, RCP-3, RCP-5) all validate against them. Receipts also arrive as PDF, while the Gemini call takes image parts and the claim's Receipt tab embeds a picture. The app is a set of flat Python modules under app/; pypdfium2 is already pinned in app/requirements.txt.

## Decision
1. app/lists.py is the one source of the template's fixed values. Categories, countries of booking, Chargeable options and office currencies are code constants, and tests compare them with template/expense-claim-template.xlsx. Clients, projects and "validated by" are read from the template once per process, in read-only mode. Other modules import lists; lists imports none of them. The app never writes the template.
2. A PDF upload is detected by content and rendered on the server by app/pdf_pages.py with pypdfium2 and Pillow: at most 3 pages, at 144 dpi, in RGB. The model receives the page images. The app stores one stacked PNG per receipt and never stores the PDF.

## Consequences
- pypdfium2 (native PDFium) enters the runtime path. PDFium is not thread-safe, so rendering runs on the event loop of the async endpoint.
- A change to a fixed list in the template needs a code change; the comparison test fails until the constant follows.
- Stored receipt files are always images, so the image route, the page preview (RCP-3) and the Receipt tab (RCP-5) handle images only.
- Rejected: sending the PDF to Gemini as a file, because the claim must keep one picture of what the model read, and the OpenAI-compatible endpoint takes image parts.
