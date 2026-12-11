"""Part B of RCP-1: the full extraction rules, the parser and the extract endpoint's errors."""
import json

import pytest
import requests
from fastapi.testclient import TestClient

import lists
import main
import vision

client = TestClient(main.app, base_url="http://127.0.0.1")
DEFAULT_URL = "https://generativelanguage.googleapis.com/v1beta/openai"


class FakeResponse:
    def __init__(self, status_code=200, body=None, text=""):
        self.status_code = status_code
        self._body = body
        self.text = text

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


def answer(content):
    return FakeResponse(body={"choices": [{"message": {"content": content}}]})


def reply(**fields):
    base = {"vendor": None, "date": None, "amount": None, "currency": None, "category": "Supplies",
            "country_of_booking": None, "remarks": None}
    base.update(fields)
    return json.dumps(base)


# Parser: remarks


def test_parse_cleans_remarks_and_prefixes_the_vendor():
    result = vision.parse_extraction_response(
        '{"vendor": "KLIA Ekspres", "date": "2026-10-22", "amount": 55, "currency": "MYR", '
        '"category": "Transportation fee", "remarks": "Airport train, KL Sentral to Terminal 1; paid by card 5540"}')
    assert result.category == "Transportation fee"
    assert result.description == "Transport"
    assert result.remarks == "KLIA Ekspres: Airport train, KL Sentral to Terminal 1"


def test_parse_drops_fees_payment_and_receipt_numbers_from_remarks():
    result = vision.parse_extraction_response(reply(
        vendor="Traveloka", category="Flight",
        remarks="Traveloka: flights JKT-SIN 5 Oct and SIN-JKT 9 Oct, Rp50,000 service fee incl. PPN, "
                "paid Bank Virtual Account, receipt #1234567890123456789"))
    assert result.remarks == "Traveloka: flights JKT-SIN 5 Oct and SIN-JKT 9 Oct"


def test_parse_keeps_remarks_that_name_the_vendors_first_word():
    result = vision.parse_extraction_response(reply(
        vendor="Massuro T3I 02", category="Meal", remarks="Nasi goreng at Massuro, Soekarno-Hatta Terminal 3"))
    assert result.remarks == "Nasi goreng at Massuro, Soekarno-Hatta Terminal 3"


def test_parse_drops_the_payment_method_and_maps_coffee_to_meals():
    result = vision.parse_extraction_response(reply(
        vendor="Fore Coffee", category="Coffee", remarks="Iced latte at Fore Coffee; paid BCA"))
    assert result.remarks == "Iced latte at Fore Coffee"
    assert result.description == "Meals"


def test_parse_keeps_a_vendor_name_with_an_apostrophe():
    result = vision.parse_extraction_response(reply(
        vendor="O'Briens", category="Meal", remarks="Lunch at O'Briens, KLIA airport"))
    assert result.remarks == "Lunch at O'Briens, KLIA airport"


def test_parse_matches_a_curly_apostrophe_in_remarks_with_the_vendor():
    result = vision.parse_extraction_response(reply(
        vendor="O'Briens", category="Meal", remarks="Lunch at O’Briens"))
    assert result.remarks == "Lunch at O’Briens"


def test_parse_keeps_remarks_whole_when_every_part_is_noise():
    assert vision.parse_extraction_response(reply(category="Taxi", remarks="Paid by card")).remarks == "Paid by card"


def test_parse_uses_the_vendor_when_remarks_are_empty():
    result = vision.parse_extraction_response(reply(vendor="Bluebird", category="Taxi", remarks=" "))
    assert result.remarks == "Bluebird"


def test_parse_compares_the_first_8_characters_of_a_vendor_without_a_long_word():
    kept = vision.parse_extraction_response(reply(vendor="7 A1 B2 C3", category="Supplies", remarks="7 a1 b2 pens"))
    prefixed = vision.parse_extraction_response(reply(vendor="7 A1 B2 C3", category="Supplies", remarks="Pens"))
    assert kept.remarks == "7 a1 b2 pens"
    assert prefixed.remarks == "7 A1 B2 C3: Pens"


def test_parse_gives_no_remarks_without_vendor_or_remarks():
    assert vision.parse_extraction_response(reply(category="Taxi", remarks="")).remarks is None


# Parser: category, country, JSON


def test_parse_reads_a_lower_case_category_with_every_other_field_null():
    result = vision.parse_extraction_response(reply(category="coffee"))
    assert result.category == "Coffee"
    assert (result.vendor, result.date, result.amount, result.currency, result.country_of_booking,
            result.remarks) == (None,) * 6


def test_parse_refuses_a_category_outside_the_template_list():
    with pytest.raises(vision.InvalidCategory) as info:
        vision.parse_extraction_response(reply(category="Snacks"))
    assert str(info.value) == ("Model returned category 'Snacks', which is not one of the template's fixed values: "
                               f"{lists.CATEGORIES}")
    assert isinstance(info.value, vision.ExtractionError)


def test_parse_refuses_text_that_is_not_json_with_its_repr():
    with pytest.raises(vision.ExtractionError) as info:
        vision.parse_extraction_response("not json at all")
    assert str(info.value) == "Model response was not valid JSON: 'not json at all'"


def test_parse_reads_a_reply_in_a_fenced_json_block():
    assert vision.parse_extraction_response(f"```json\n{reply(category='Taxi')}\n```").category == "Taxi"


def test_parse_matches_the_country_of_booking_case_insensitively():
    assert vision.parse_extraction_response(reply(country_of_booking="malaysia")).country_of_booking == "Malaysia"


def test_parse_gives_no_country_for_one_outside_the_list():
    assert vision.parse_extraction_response(reply(country_of_booking="Brazil")).country_of_booking is None


# Prompt and request


def test_prompt_lists_every_category_and_country():
    for value in lists.CATEGORIES + lists.COUNTRIES_OF_BOOKING:
        assert value in vision._PROMPT
    assert repr(lists.CATEGORIES) in vision._PROMPT
    assert repr(lists.COUNTRIES_OF_BOOKING) in vision._PROMPT


@pytest.mark.parametrize("phrase", ["strict JSON", "no markdown fences", "country_of_booking", "`Meal`",
                                    "check-in date", "never the payer's country", "null",
                                    "under 80 characters", "KLIA Ekspres train, KL Sentral to KLIA T1"])
def test_prompt_states_the_extraction_rules(phrase):
    assert phrase in vision._PROMPT


def test_request_sends_the_prompt_first_and_waits_60_seconds(monkeypatch):
    seen = {}

    def fake_post(url, headers, json, timeout):
        seen.update(json=json, timeout=timeout)
        return answer(reply(category="Taxi"))

    monkeypatch.setattr(vision.requests, "post", fake_post)
    vision.extract_receipt_images([("image/jpeg", b"jpeg")])
    assert seen["timeout"] == 60
    assert seen["json"]["response_format"] == {"type": "json_object"}
    assert seen["json"]["messages"][0]["content"][0] == {"type": "text", "text": vision._PROMPT}


def test_missing_key_names_the_env_file(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(vision.ExtractionError) as info:
        vision.extract_receipt_images([("image/png", b"x")])
    assert str(info.value) == "GEMINI_API_KEY is not set. Add it to app/.env."


def test_other_request_failure_says_gemini_could_not_read_the_receipt(monkeypatch):
    def slow(*args, **kwargs):
        raise requests.Timeout("read timed out")

    monkeypatch.setattr(vision.requests, "post", slow)
    with pytest.raises(vision.ExtractionError) as info:
        vision.extract_receipt_images([("image/png", b"x")])
    assert str(info.value) == "Gemini could not read the receipt: read timed out"


def test_error_status_says_gemini_could_not_read_the_receipt(monkeypatch):
    monkeypatch.setattr(vision.requests, "post", lambda *a, **k: FakeResponse(
        status_code=503, body={"error": {"message": "overloaded"}}))
    with pytest.raises(vision.ExtractionError) as info:
        vision.extract_receipt_images([("image/png", b"x")])
    assert str(info.value) == "Gemini could not read the receipt: 503: overloaded"


# Endpoint


def _stub(monkeypatch, result=None, error=None):
    calls = []

    def fake(images, timeout=60):
        calls.append(images)
        if error is not None:
            raise error
        return result

    monkeypatch.setattr(vision, "extract_receipt_images", fake)
    return calls


def test_extract_returns_category_description_and_country(monkeypatch):
    _stub(monkeypatch, vision.parse_extraction_response(reply(
        vendor="Kopi Satu", category="Coffee", country_of_booking="Malaysia", remarks="Coffee at Kopi Satu")))
    response = client.post("/api/extract", files={"file": ("cafe.png", b"png-bytes", "image/png")})
    assert response.status_code == 200
    body = response.json()
    assert body["category"] == "Coffee"
    assert body["description"] == "Meals"
    assert body["country_of_booking"] == "Malaysia"
    assert {"receipt_id", "image_url", "vendor", "date", "amount", "currency", "remarks"} <= set(body)
    assert "raw_response" not in body


def test_extract_sends_unreadable_fields_as_null(monkeypatch):
    _stub(monkeypatch, vision.parse_extraction_response(reply(category="Taxi")))
    body = client.post("/api/extract", files={"file": ("taxi.png", b"png", "image/png")}).json()
    assert [body[k] for k in ("vendor", "date", "amount", "currency", "country_of_booking", "remarks")] == [None] * 6


def test_extract_refuses_a_category_outside_the_list_with_422(monkeypatch):
    def invalid(images, timeout=60):
        return vision.parse_extraction_response(reply(category="Snacks"))

    monkeypatch.setattr(vision, "extract_receipt_images", invalid)
    response = client.post("/api/extract", files={"file": ("a.png", b"png", "image/png")})
    assert response.status_code == 422
    assert "'Snacks'" in response.json()["detail"]


def test_extract_without_a_key_is_500_and_stores_nothing(monkeypatch, tmp_path):
    calls = _stub(monkeypatch, None)
    monkeypatch.setenv("GEMINI_API_KEY", "")
    response = client.post("/api/extract", files={"file": ("a.png", b"png", "image/png")})
    assert response.status_code == 500
    assert response.json()["detail"] == "GEMINI_API_KEY is not set. Add it to app/.env."
    assert calls == []
    assert list(tmp_path.iterdir()) == []


def test_extract_reports_an_unreachable_gemini_with_422(monkeypatch):
    def refused(*args, **kwargs):
        raise requests.ConnectionError("refused")

    monkeypatch.setattr(vision.requests, "post", refused)
    response = client.post("/api/extract", files={"file": ("a.png", b"png", "image/png")})
    assert response.status_code == 422
    assert response.json()["detail"] == (f"Can't reach Gemini at {DEFAULT_URL}. "
                                         "Check the network connection and press Retry.")


def test_extract_reports_a_gemini_error_status_with_422(monkeypatch):
    monkeypatch.setattr(vision.requests, "post", lambda *a, **k: FakeResponse(
        status_code=400, body=[{"error": {"message": "API key not valid."}}]))
    response = client.post("/api/extract", files={"file": ("a.png", b"png", "image/png")})
    assert response.status_code == 422
    assert response.json()["detail"] == "Gemini could not read the receipt: 400: API key not valid."


def test_extract_reports_a_reply_that_is_not_json_with_422(monkeypatch):
    monkeypatch.setattr(vision.requests, "post", lambda *a, **k: answer("oops"))
    response = client.post("/api/extract", files={"file": ("a.png", b"png", "image/png")})
    assert response.status_code == 422
    assert response.json()["detail"] == "Model response was not valid JSON: 'oops'"


@pytest.mark.parametrize("content", ["[1, 2]", '{"vendor": "Kopi Satu"}'])
def test_extract_ends_with_500_for_json_without_a_category_object(monkeypatch, content):
    monkeypatch.setattr(vision.requests, "post", lambda *a, **k: answer(content))
    lenient = TestClient(main.app, base_url="http://127.0.0.1", raise_server_exceptions=False)
    response = lenient.post("/api/extract", files={"file": ("a.png", b"png", "image/png")})
    assert response.status_code == 500
