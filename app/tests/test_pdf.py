import io
from concurrent.futures import ThreadPoolExecutor

import pypdfium2 as pdfium
import pytest
from PIL import Image

import pdf_pages


def blank_pdf(pages: int) -> bytes:
    doc = pdfium.PdfDocument.new()
    try:
        for _ in range(pages):
            doc.new_page(200, 300).close()
        buffer = io.BytesIO()
        doc.save(buffer)
        return buffer.getvalue()
    finally:
        doc.close()


def test_five_page_pdf_renders_the_first_three_pages():
    pages = pdf_pages.render_pages(blank_pdf(5))
    assert [(p.size, p.mode) for p in pages] == [((400, 600), "RGB")] * 3
    stacked = pdf_pages.stack(pages)
    assert (stacked.size, stacked.mode) == ((400, 1800), "RGB")


def test_one_page_pdf_stacks_to_itself():
    pages = pdf_pages.render_pages(blank_pdf(1))
    assert [p.size for p in pages] == [(400, 600)]
    assert pdf_pages.stack(pages) is pages[0]


def test_stack_pads_narrow_pages_with_white():
    narrow = Image.new("RGB", (100, 50), "black")
    wide = Image.new("RGB", (200, 50), "black")
    stacked = pdf_pages.stack([narrow, wide])
    assert stacked.size == (200, 100)
    assert stacked.getpixel((150, 10)) == (255, 255, 255)
    assert stacked.getpixel((50, 10)) == (0, 0, 0)
    assert stacked.getpixel((150, 60)) == (0, 0, 0)


def test_broken_pdf_raises_pdf_error_with_advice():
    with pytest.raises(pdf_pages.PdfError, match="upload that") as info:
        pdf_pages.render_pages(b"%PDF-1.4 not really a pdf")
    assert isinstance(info.value, ValueError)
    assert str(info.value) == ("Can't open this PDF: it is damaged or password-protected. "
                               "Save or screenshot the receipt as an image and upload that.")


def test_pdf_with_leading_junk_is_detected_and_renders():
    data = b"x" * 40 + blank_pdf(1)
    assert pdf_pages.is_pdf(data)
    assert len(pdf_pages.render_pages(data)) == 1


def test_is_pdf_looks_only_at_the_first_1024_bytes():
    assert not pdf_pages.is_pdf(b"\xff\xd8 jpeg")
    assert not pdf_pages.is_pdf(b"x" * 1024 + b"%PDF-")
    assert pdf_pages.is_pdf(b"x" * 1019 + b"%PDF-")


def test_zero_page_pdf_says_no_pages(monkeypatch):
    class Empty:
        closed = False

        def __init__(self, data):
            pass

        def __len__(self):
            return 0

        def close(self):
            Empty.closed = True

    monkeypatch.setattr(pdf_pages.pdfium, "PdfDocument", Empty)
    with pytest.raises(pdf_pages.PdfError, match="^This PDF has no pages.$"):
        pdf_pages.render_pages(b"%PDF-1.4")
    assert Empty.closed


def test_page_render_failure_gives_the_same_advice(monkeypatch):
    def broken(self, *args, **kwargs):
        raise pdfium.PdfiumError("render failed")

    monkeypatch.setattr(pdfium.PdfPage, "render", broken)
    with pytest.raises(pdf_pages.PdfError, match="upload that"):
        pdf_pages.render_pages(blank_pdf(1))


def test_concurrent_renders_all_succeed():
    data = blank_pdf(2)
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: len(pdf_pages.render_pages(data)), range(8)))
    assert results == [2] * 8


def test_png_bytes_is_png():
    assert pdf_pages.png_bytes(Image.new("RGB", (4, 4), "white")).startswith(b"\x89PNG")
