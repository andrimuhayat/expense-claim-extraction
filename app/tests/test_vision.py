import pytest
import requests

import lists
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


GOOD = '{"vendor": "Kopi Satu", "date": "2026-10-03", "amount": 18.5, "currency": "myr", "category": "Coffee", "country_of_booking": null, "remarks": "Coffee at Kopi Satu"}'


def test_parse_reads_the_five_fields():
    result = vision.parse_extraction_response(GOOD)
    assert result.as_dict() == {
        "vendor": "Kopi Satu", "date": "2026-10-03", "amount": 18.5, "currency": "myr",
        "remarks": "Coffee at Kopi Satu", "category": "Coffee", "description": "Meals",
        "country_of_booking": None,
    }


def test_parse_accepts_a_fenced_answer():
    assert vision.parse_extraction_response(f"```json\n{GOOD}\n```").vendor == "Kopi Satu"


def test_parse_turns_bad_values_into_none():
    result = vision.parse_extraction_response(
        '{"vendor": " ", "date": "3 Oct 2026", "amount": "1,250.00", "currency": null, "remarks": null, '
        '"category": "Coffee"}')
    assert result.as_dict() == {"vendor": None, "date": "3 Oct 2026", "amount": "1,250.00", "currency": None,
                                "remarks": None, "category": "Coffee", "description": "Meals",
                                "country_of_booking": None}


@pytest.mark.parametrize("content", ["not json", ""])
def test_parse_refuses_an_answer_that_is_no_json_object(content):
    with pytest.raises(vision.ExtractionError):
        vision.parse_extraction_response(content)


def test_parse_lets_a_json_reply_that_is_no_object_end_in_an_uncaught_error():
    with pytest.raises(TypeError):
        vision.parse_extraction_response("[1, 2]")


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


# --- RCP-1 part B: category, country, remarks, prompt and error texts ---

def _reply(**fields):
    import json as _json
    base = {"vendor": None, "date": None, "amount": None, "currency": None, "category": "Taxi",
            "country_of_booking": None, "remarks": None}
    base.update(fields)
    return _json.dumps(base)


def test_parse_matches_category_case_insensitively_and_nulls_the_rest():
    result = vision.parse_extraction_response(_reply(category="coffee"))
    assert result.category == "Coffee"
    assert result.description == "Meals"
    assert (result.vendor, result.date, result.amount, result.currency,
            result.country_of_booking, result.remarks) == (None,) * 6


def test_parse_refuses_a_category_outside_the_list():
    with pytest.raises(vision.InvalidCategory) as info:
        vision.parse_extraction_response(_reply(category="Snacks"))
    assert str(info.value) == (
        f"Model returned category 'Snacks', which is not one of the template's fixed values: {lists.CATEGORIES}")
    assert issubclass(vision.InvalidCategory, vision.ExtractionError)


@pytest.mark.parametrize("value", [None, 5])
def test_parse_refuses_a_null_or_numeric_category(value):
    with pytest.raises(vision.InvalidCategory):
        vision.parse_extraction_response(_reply(category=value))


def test_parse_reports_invalid_json_with_the_content():
    with pytest.raises(vision.ExtractionError) as info:
        vision.parse_extraction_response("not json at all")
    assert str(info.value) == "Model response was not valid JSON: 'not json at all'"


def test_parse_accepts_a_fenced_json_block():
    assert vision.parse_extraction_response(f"```json\n{_reply(category='Taxi')}\n```").category == "Taxi"


def test_parse_matches_country_or_gives_none():
    assert vision.parse_extraction_response(_reply(country_of_booking="malaysia")).country_of_booking == "Malaysia"
    assert vision.parse_extraction_response(_reply(country_of_booking="Brazil")).country_of_booking is None


def test_parse_passes_date_amount_currency_through():
    result = vision.parse_extraction_response(_reply(amount="1,250.00", currency="myr", date="3 Oct 2026"))
    assert (result.amount, result.currency, result.date) == ("1,250.00", "myr", "3 Oct 2026")


def test_parse_lets_a_missing_category_key_raise():
    with pytest.raises(KeyError):
        vision.parse_extraction_response('{"vendor": "x"}')


@pytest.mark.parametrize("vendor, category, remarks, expected", [
    ("KLIA Ekspres", "Transportation fee",
     "Airport train, KL Sentral to Terminal 1; paid by card 5540",
     "KLIA Ekspres: Airport train, KL Sentral to Terminal 1"),
    ("Traveloka", "Flight",
     "Traveloka: flights JKT-SIN 5 Oct and SIN-JKT 9 Oct, Rp50,000 service fee incl. PPN, "
     "paid Bank Virtual Account, receipt #1234567890123456789",
     "Traveloka: flights JKT-SIN 5 Oct and SIN-JKT 9 Oct"),
    ("Massuro T3I 02", "Meal", "Nasi goreng at Massuro, Soekarno-Hatta Terminal 3",
     "Nasi goreng at Massuro, Soekarno-Hatta Terminal 3"),
    ("Fore Coffee", "Coffee", "Iced latte at Fore Coffee; paid BCA", "Iced latte at Fore Coffee"),
    ("O'Briens", "Meal", "Lunch at O'Briens, KLIA airport", "Lunch at O'Briens, KLIA airport"),
    ("Grab", "Taxi", "paid by card", "Grab: paid by card"),
    ("Grab", "Taxi", None, "Grab"),
    (None, "Taxi", None, None),
    (None, "Taxi", "Taxi ride", "Taxi ride"),
])
def test_remarks_drop_noise_and_name_the_vendor(vendor, category, remarks, expected):
    result = vision.parse_extraction_response(_reply(vendor=vendor, category=category, remarks=remarks))
    assert result.remarks == expected
    assert result.description == lists.description_for(category)


def test_prompt_lists_every_category_and_country():
    assert all(c in vision.PROMPT for c in lists.CATEGORIES)
    assert all(c in vision.PROMPT for c in lists.COUNTRIES_OF_BOOKING)


def test_prompt_states_the_rules():
    for text in ("Meal", "check-in", "null", "80 characters", "category", "country_of_booking", "remarks"):
        assert text in vision.PROMPT


def test_connection_error_gives_the_retry_advice(monkeypatch):
    def boom(*args, **kwargs):
        raise requests.ConnectionError("Bearer test-key refused")

    monkeypatch.setattr(vision.requests, "post", boom)
    with pytest.raises(vision.ExtractionError) as info:
        vision.extract_receipt_images([("image/png", b"x")])
    assert str(info.value) == ("Can't reach Gemini at https://generativelanguage.googleapis.com/v1beta/openai. "
                               "Check the network connection and press Retry.")
    assert "test-key" not in str(info.value)


def test_timeout_is_a_read_failure(monkeypatch):
    def boom(*args, **kwargs):
        raise requests.ReadTimeout("Bearer test-key slow")

    monkeypatch.setattr(vision.requests, "post", boom)
    with pytest.raises(vision.ExtractionError) as info:
        vision.extract_receipt_images([("image/png", b"x")])
    assert str(info.value) == "Gemini could not read the receipt: ReadTimeout"


def test_http_error_status_is_a_read_failure(monkeypatch):
    monkeypatch.setattr(vision.requests, "post", lambda *a, **k: FakeResponse(
        status_code=400, body=[{"error": {"message": "API key not valid."}}]))
    with pytest.raises(vision.ExtractionError) as info:
        vision.extract_receipt_images([("image/png", b"x")])
    assert str(info.value) == "Gemini could not read the receipt: 400: API key not valid."


def test_missing_key_text(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(vision.ExtractionError) as info:
        vision.extract_receipt_images([("image/png", b"x")])
    assert str(info.value) == "GEMINI_API_KEY is not set. Add it to app/.env."


def test_empty_image_list_is_refused():
    with pytest.raises(vision.ExtractionError, match="No receipt image to read."):
        vision.extract_receipt_images([])


def test_several_images_get_the_pages_suffix(monkeypatch):
    seen = []
    monkeypatch.setattr(vision.requests, "post",
                        lambda url, headers, json, timeout: seen.append(json) or answer(_reply()))
    vision.extract_receipt_images([("image/png", b"a"), ("image/png", b"b")])
    vision.extract_receipt_images([("image/png", b"a")])
    assert seen[0]["messages"][0]["content"][0]["text"] == (
        vision.PROMPT + " The 2 images are consecutive pages of this one receipt.")
    assert seen[1]["messages"][0]["content"][0]["text"] == vision.PROMPT
