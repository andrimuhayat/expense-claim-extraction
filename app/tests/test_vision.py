import pytest
import requests

import vision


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


GOOD = ('{"vendor": "Kopi Satu", "date": "2026-10-03", "amount": 18.5, "currency": "MYR", '
        '"category": "Coffee", "country_of_booking": "Malaysia", "remarks": "Coffee at Kopi Satu"}')


def test_parse_reads_every_claim_field():
    result = vision.parse_extraction_response(GOOD)
    assert result.as_dict() == {
        "vendor": "Kopi Satu", "date": "2026-10-03", "amount": 18.5, "currency": "MYR",
        "category": "Coffee", "description": "Meals", "country_of_booking": "Malaysia",
        "remarks": "Coffee at Kopi Satu",
    }
    assert result.raw_response == GOOD


def test_parse_accepts_a_fenced_answer():
    assert vision.parse_extraction_response(f"```json\n{GOOD}\n```").vendor == "Kopi Satu"


def test_parse_passes_date_amount_and_currency_through_and_blanks_empty_text():
    result = vision.parse_extraction_response(
        '{"vendor": " ", "date": "3 Oct 2026", "amount": "1,250.00", "currency": null, '
        '"category": "Hotel", "remarks": null}')
    assert result.as_dict() == {
        "vendor": None, "date": "3 Oct 2026", "amount": "1,250.00", "currency": None,
        "category": "Hotel", "description": "Hotel", "country_of_booking": None, "remarks": None,
    }


@pytest.mark.parametrize("content", ["not json", ""])
def test_parse_refuses_an_answer_that_is_no_json(content):
    with pytest.raises(vision.ExtractionError, match="Model response was not valid JSON: "):
        vision.parse_extraction_response(content)


@pytest.mark.parametrize("content", ["[1, 2]", '{"vendor": "Kopi Satu"}'])
def test_parse_leaves_json_without_a_category_object_uncaught(content):
    with pytest.raises(Exception) as info:
        vision.parse_extraction_response(content)
    assert not isinstance(info.value, vision.ExtractionError)


def test_request_goes_to_gemini_with_key_model_and_image(monkeypatch):
    seen = {}

    def fake_post(url, headers, json, timeout):
        seen.update(url=url, headers=headers, json=json)
        return answer(GOOD)

    monkeypatch.setattr(vision.requests, "post", fake_post)
    result = vision.extract_receipt_images([("image/png", b"png-bytes")])

    assert result.amount == 18.5
    assert seen["url"] == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    assert seen["headers"]["Authorization"] == "Bearer test-key"
    assert seen["json"]["model"] == "gemini-3.5-flash"
    parts = seen["json"]["messages"][0]["content"]
    assert parts[0]["type"] == "text"
    assert parts[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_model_and_endpoint_come_from_the_environment(monkeypatch):
    seen = {}
    monkeypatch.setenv("GEMINI_MODEL", "other-model")
    monkeypatch.setenv("GEMINI_BASE_URL", "http://127.0.0.1:9999/v1/")
    monkeypatch.setattr(vision.requests, "post",
                        lambda url, headers, json, timeout: seen.update(url=url, model=json["model"]) or answer(GOOD))
    vision.extract_receipt_images([("image/png", b"x")])
    assert seen == {"url": "http://127.0.0.1:9999/v1/chat/completions", "model": "other-model"}


def test_missing_key_is_reported_before_any_call(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(vision.ExtractionError, match="GEMINI_API_KEY"):
        vision.extract_receipt_images([("image/png", b"x")])


def test_gemini_error_status_carries_its_message(monkeypatch):
    monkeypatch.setattr(vision.requests, "post", lambda *a, **k: FakeResponse(
        status_code=400, body=[{"error": {"message": "API key not valid."}}]))
    with pytest.raises(vision.ExtractionError, match="400: API key not valid"):
        vision.extract_receipt_images([("image/png", b"x")])


def test_connection_failure_hides_the_key(monkeypatch):
    def boom(*args, **kwargs):
        raise requests.ConnectionError("Bearer test-key refused")

    monkeypatch.setattr(vision.requests, "post", boom)
    with pytest.raises(vision.ExtractionError) as info:
        vision.extract_receipt_images([("image/png", b"x")])
    assert "test-key" not in str(info.value)
    assert str(info.value) == ("Can't reach Gemini at https://generativelanguage.googleapis.com/v1beta/openai. "
                               "Check the network connection and press Retry.")
