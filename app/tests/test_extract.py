from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main
import vision

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
REPLY = ('{"vendor": "Kopi Satu", "date": "2026-10-03", "amount": 18.5, "currency": "MYR", "category": "Coffee", '
         '"country_of_booking": "Malaysia", "remarks": "Iced latte at Kopi Satu"}')

client = TestClient(main.app, base_url="http://127.0.0.1")
server = TestClient(main.app, base_url="http://127.0.0.1", raise_server_exceptions=False)


@pytest.fixture
def model(monkeypatch):
    """The model call, stubbed: records the image list of each call and answers REPLY."""
    calls = []

    def fake(images, timeout=60):
        calls.append(images)
        return vision.parse_extraction_response(REPLY)

    monkeypatch.setattr(vision, "extract_receipt_images", fake)
    return calls


def test_reply_without_a_category_key_ends_in_500(monkeypatch):
    monkeypatch.setattr(vision, "extract_receipt_images",
                        lambda images, timeout=60: vision.parse_extraction_response('{"vendor": "Kopi Satu"}'))
    response = server.post("/api/extract", files={"file": ("a.png", b"x", "image/png")})
    assert response.status_code == 500


def test_extract_returns_category_description_and_country(model):
    data = (SAMPLES / "receipt-01-cafe-myr.png").read_bytes()
    response = client.post("/api/extract", files={"file": ("receipt-01-cafe-myr.png", data, "image/png")})
    assert response.status_code == 200
    body = response.json()
    assert (body["category"], body["description"], body["country_of_booking"]) == ("Coffee", "Meals", "Malaysia")
    assert "raw_response" not in body


def test_extract_refuses_a_category_outside_the_template(monkeypatch):
    monkeypatch.setattr(vision, "extract_receipt_images",
                        lambda images, timeout=60: vision.parse_extraction_response('{"category": "Snacks"}'))
    response = client.post("/api/extract", files={"file": ("a.png", b"x", "image/png")})
    assert response.status_code == 422
    assert "'Snacks'" in response.json()["detail"]


def test_missing_key_is_500_before_the_upload_is_stored(monkeypatch, model, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    response = client.post("/api/extract", files={"file": ("a.png", b"x", "image/png")})
    assert response.status_code == 500
    assert response.json()["detail"] == "GEMINI_API_KEY is not set. Add it to app/.env."
    assert model == []
    assert list(tmp_path.iterdir()) == []
