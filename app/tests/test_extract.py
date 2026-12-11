from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main
import vision

client = TestClient(main.app, base_url="http://127.0.0.1")
SAMPLES = Path(__file__).resolve().parent.parent.parent / "samples"
RECEIPT = vision.ExtractedReceipt(
    "Kopi Satu", "2026-10-03", 18.5, "MYR", "Coffee at Kopi Satu",
    category="Coffee", description="Meals", country_of_booking="Malaysia")


@pytest.fixture
def gemini(monkeypatch):
    calls = []

    def fake(images, timeout=60):
        calls.append(images)
        return RECEIPT

    monkeypatch.setattr(vision, "extract_receipt_images", fake)
    return calls


def _post_sample(name="receipt-01-cafe-myr.png", content_type="image/png"):
    return client.post("/api/extract", files={"file": (name, (SAMPLES / name).read_bytes(), content_type)})


def test_extract_returns_category_description_and_country(gemini):
    response = _post_sample()
    assert response.status_code == 200
    body = response.json()
    assert (body["category"], body["description"], body["country_of_booking"]) == ("Coffee", "Meals", "Malaysia")
    assert "raw_response" not in body


def test_extract_maps_invalid_category_to_422(monkeypatch):
    def fake(images, timeout=60):
        raise vision.InvalidCategory("Model returned category 'Snacks', which is not one of the template's fixed values")

    monkeypatch.setattr(vision, "extract_receipt_images", fake)
    response = _post_sample()
    assert response.status_code == 422
    assert "'Snacks'" in response.json()["detail"]


def test_extract_refuses_without_a_key_before_storing(gemini, monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    response = _post_sample()
    assert response.status_code == 500
    assert response.json()["detail"] == "GEMINI_API_KEY is not set. Add it to app/.env."
    assert list(tmp_path.iterdir()) == []
    assert gemini == []
