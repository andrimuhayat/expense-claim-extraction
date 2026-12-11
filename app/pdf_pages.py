"""Renders the first pages of a PDF receipt as images, so the model reads what a person would see."""
from __future__ import annotations

import io

import pypdfium2 as pdfium
from PIL import Image

MAX_PAGES = 3
SCALE = 2.0  # 144 dpi: a PDF point is 1/72 inch

_MAGIC = b"%PDF-"
_ADVICE = ("Can't open this PDF: it is damaged or password-protected. "
           "Save or screenshot the receipt as an image and upload that.")


class PdfError(ValueError):
    """The PDF cannot be read. The message is shown to the user."""


def is_pdf(data: bytes) -> bool:
    return _MAGIC in data[:1024]


def render_pages(data: bytes, max_pages: int = MAX_PAGES, scale: float = SCALE) -> list[Image.Image]:
    offset = data.find(_MAGIC)
    if offset > 0:
        data = data[offset:]
    try:
        document = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        raise PdfError(_ADVICE) from exc
    try:
        count = len(document)
        if count == 0:
            raise PdfError("This PDF has no pages.")
        images = []
        for index in range(min(count, max_pages)):
            page = None
            try:
                page = document[index]
                images.append(page.render(scale=scale).to_pil().convert("RGB"))
            except pdfium.PdfiumError as exc:
                raise PdfError(_ADVICE) from exc
            finally:
                if page is not None:
                    page.close()
        return images
    finally:
        document.close()


def stack(pages: list[Image.Image]) -> Image.Image:
    if len(pages) == 1:
        return pages[0]
    canvas = Image.new("RGB", (max(p.width for p in pages), sum(p.height for p in pages)), (255, 255, 255))
    top = 0
    for page in pages:
        canvas.paste(page, (0, top))
        top += page.height
    return canvas


def png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()
