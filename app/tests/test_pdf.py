import io

import pypdfium2 as pdfium
import pytest
from PIL import Image

import pdf_pages


def blank_pdf(pages: int, width: float = 200, height: float = 300) -> bytes:
    doc = pdfium.PdfDocument.new()
    for _ in range(pages):
        doc.new_page(width, height)
    buffer = io.BytesIO()
    doc.save(buffer)
    doc.close()
    return buffer.getvalue()


def test_five_page_pdf_renders_three_rgb_pages():
    pages = pdf_pages.render_pages(blank_pdf(5))
    assert len(pages) == 3
    assert all(p.size == (400, 600) and p.mode == "RGB" for p in pages)
    assert pdf_pages.stack(pages).size == (400, 1800)


def test_one_page_pdf_stacks_to_the_same_image():
    (page,) = pdf_pages.render_pages(blank_pdf(1))
    assert pdf_pages.stack([page]) is page


def test_stack_uses_the_widest_page_on_white():
    stacked = pdf_pages.stack([Image.new("RGB", (100, 50), (0, 0, 0)), Image.new("RGB", (200, 50), (0, 0, 0))])
    assert stacked.size == (200, 100)
    assert stacked.getpixel((150, 25)) == (255, 255, 255)


def test_broken_pdf_raises_pdf_error_with_advice():
    with pytest.raises(pdf_pages.PdfError, match="upload that"):
        pdf_pages.render_pages(b"%PDF-1.4 not really a pdf")


def test_pdf_error_is_a_value_error():
    assert issubclass(pdf_pages.PdfError, ValueError)


def test_junk_before_header_still_renders():
    data = b"x" * 40 + blank_pdf(1)
    assert pdf_pages.is_pdf(data)
    assert len(pdf_pages.render_pages(data)) == 1


def test_is_pdf_looks_only_at_the_first_1024_bytes():
    assert pdf_pages.is_pdf(b"x" * 1100 + b"%PDF-") is False
    assert pdf_pages.is_pdf(b"not a pdf") is False


def test_png_bytes_is_a_png():
    assert pdf_pages.png_bytes(Image.new("RGB", (4, 4))).startswith(b"\x89PNG")
