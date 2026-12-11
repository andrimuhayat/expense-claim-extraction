import pytest
from fastapi.testclient import TestClient

import main
import vision

client = TestClient(main.app, base_url="http://127.0.0.1")
SAMPLES = main.APP_DIR.parent / "samples"
FIELDS = vision.ExtractedReceipt(
    "Kopi Satu", "2026-10-03", 18.5, "MYR", "Coffee at Kopi Satu",
    category="Coffee", description="Meals", country_of_booking="Malaysia")


@pytest.fixture
def stub(monkeypatch):
    calls = []

    def fake(images, timeout=60):
        calls.append(images)
        return FIELDS

    monkeypatch.setattr(vision, "extract_receipt_images", fake)
    return calls


def post_sample(name, media_type="image/png"):
    return client.post("/api/extract", files={"file": (name, (SAMPLES / name).read_bytes(), media_type)})


def test_extract_returns_category_description_and_country(stub):
    response = post_sample("receipt-01-cafe-myr.png")
    assert response.status_code == 200
    body = response.json()
    assert (body["category"], body["description"], body["country_of_booking"]) == ("Coffee", "Meals", "Malaysia")
    assert "raw_response" not in body


def test_invalid_category_is_422_naming_the_value(monkeypatch):
    def fail(images, timeout=60):
        raise vision.InvalidCategory("Model returned category 'Snacks', which is not one of the template's fixed values")

    monkeypatch.setattr(vision, "extract_receipt_images", fail)
    response = post_sample("receipt-01-cafe-myr.png")
    assert response.status_code == 422
    assert "'Snacks'" in response.json()["detail"]


def test_missing_key_is_500_before_the_upload_is_stored(monkeypatch, stub, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    response = post_sample("receipt-01-cafe-myr.png")
    assert response.status_code == 500
    assert response.json()["detail"] == vision.MISSING_KEY
    assert list(tmp_path.iterdir()) == []
    assert stub == []


def test_answer_without_category_is_500(monkeypatch):
    class Answer:
        status_code = 200

        def json(self):
            return {"choices": [{"message": {"content": '{"vendor": "x"}'}}]}

    monkeypatch.setattr(vision.requests, "post", lambda *a, **k: Answer())
    lenient = TestClient(main.app, base_url="http://127.0.0.1", raise_server_exceptions=False)
    response = lenient.post("/api/extract", files={"file": ("a.png", b"x", "image/png")})
    assert response.status_code == 500


def blank_pdf(pages: int) -> bytes:
    import io

    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument.new()
    try:
        for _ in range(pages):
            doc.new_page(200, 300).close()
        buffer = io.BytesIO()
        doc.save(buffer)
        return buffer.getvalue()
    finally:
        doc.close()


def test_two_page_pdf_is_read_as_two_png_images(stub, tmp_path):
    from PIL import Image

    response = client.post("/api/extract", files={"file": ("claim.pdf", blank_pdf(2), "application/pdf")})
    assert response.status_code == 200
    body = response.json()
    assert body["rendered_from_pdf"] is True
    assert body["pdf_pages_read"] == 2
    assert [media for media, _ in stub[0]] == ["image/png", "image/png"]
    rid = body["receipt_id"]
    assert [p.name for p in tmp_path.iterdir()] == [f"{rid}.png"]
    with Image.open(tmp_path / f"{rid}.png") as stored:
        assert stored.size == (400, 1200)
    image = client.get(body["image_url"])
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"


def test_one_page_pdf_sends_the_stored_png(stub, tmp_path):
    body = client.post("/api/extract", files={"file": ("bill.pdf", blank_pdf(1), "application/pdf")}).json()
    assert body["pdf_pages_read"] == 1
    assert stub == [[("image/png", (tmp_path / f"{body['receipt_id']}.png").read_bytes())]]


def test_pdf_is_detected_by_content_not_name(stub, tmp_path):
    body = client.post("/api/extract", files={"file": ("scan.jpg", blank_pdf(1), "image/jpeg")}).json()
    assert body["rendered_from_pdf"] is True
    assert [p.suffix for p in tmp_path.iterdir()] == [".png"]


def test_pdf_past_the_third_page_is_not_read(stub):
    body = client.post("/api/extract", files={"file": ("long.pdf", blank_pdf(5), "application/pdf")}).json()
    assert body["pdf_pages_read"] == 3
    assert len(stub[0]) == 3


def test_broken_pdf_is_422_and_nothing_is_stored(stub, tmp_path):
    response = client.post("/api/extract", files={"file": ("x.pdf", b"%PDF-1.4 broken", "application/pdf")})
    assert response.status_code == 422
    assert "upload that" in response.json()["detail"]
    assert stub == []
    assert list(tmp_path.iterdir()) == []


def test_jpeg_upload_is_not_rendered(stub, tmp_path):
    response = post_sample("receipt-05-taxi-idr.jpg", "image/jpeg")
    assert response.status_code == 200
    body = response.json()
    assert body["rendered_from_pdf"] is False
    assert body["pdf_pages_read"] is None
    assert [[media for media, _ in images] for images in stub] == [["image/jpeg"]]
    assert [p.name for p in tmp_path.iterdir()] == [f"{body['receipt_id']}.jpg"]
