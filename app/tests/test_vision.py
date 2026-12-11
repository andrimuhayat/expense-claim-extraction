import json as json_module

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


GOOD = '{"vendor": "Kopi Satu", "date": "2026-10-03", "amount": 18.5, "currency": "myr", "remarks": "Coffee at Kopi Satu", "category": "Coffee"}'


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
        '{"vendor": " ", "date": "3 Oct 2026", "amount": "1,250.00", "currency": null, "remarks": null,'
        ' "category": "Coffee"}')
    assert result.as_dict() == {
        "vendor": None, "date": "3 Oct 2026", "amount": "1,250.00", "currency": None, "remarks": None,
        "category": "Coffee", "description": "Meals", "country_of_booking": None,
    }


@pytest.mark.parametrize("content", ["not json", ""])
def test_parse_refuses_an_answer_that_is_no_json_object(content):
    with pytest.raises(vision.ExtractionError):
        vision.parse_extraction_response(content)


def test_parse_leaves_a_json_answer_that_is_no_object_uncaught():
    with pytest.raises(Exception) as info:
        vision.parse_extraction_response("[1, 2]")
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
    assert str(info.value) == ("Can't reach Gemini at https://generativelanguage.googleapis.com/v1beta/openai."
                               " Check the network connection and press Retry.")


def receipt(**fields):
    return json_module.dumps(fields)


def test_parse_applies_category_description_and_vendor_prefix():
    result = vision.parse_extraction_response(
        '{"vendor": "KLIA Ekspres", "date": "2026-10-22", "amount": 55, "currency": "MYR", '
        '"category": "Transportation fee", '
        '"remarks": "Airport train, KL Sentral to Terminal 1; paid by card 5540"}')
    assert result.category == "Transportation fee"
    assert result.description == "Transport"
    assert result.remarks == "KLIA Ekspres: Airport train, KL Sentral to Terminal 1"


@pytest.mark.parametrize("vendor, remarks, expected", [
    ("Traveloka",
     "Traveloka: flights JKT-SIN 5 Oct and SIN-JKT 9 Oct, Rp50,000 service fee incl. PPN, "
     "paid Bank Virtual Account, receipt #1234567890123456789",
     "Traveloka: flights JKT-SIN 5 Oct and SIN-JKT 9 Oct"),
    ("Massuro T3I 02", "Nasi goreng at Massuro, Soekarno-Hatta Terminal 3",
     "Nasi goreng at Massuro, Soekarno-Hatta Terminal 3"),
    ("Fore Coffee", "Iced latte at Fore Coffee; paid BCA", "Iced latte at Fore Coffee"),
    ("O'Briens", "Lunch at O'Briens, KLIA airport", "Lunch at O'Briens, KLIA airport"),
    ("O’Briens", "Lunch at O'Briens, KLIA airport", "Lunch at O'Briens, KLIA airport"),
    ("Kopi Satu", "paid by card", "Kopi Satu: paid by card"),  # all noise: the filter keeps the text
    ("Kopi Satu", "   ", "Kopi Satu"),
    ("Kopi Satu", None, "Kopi Satu"),
    (None, "Taxi to the office", "Taxi to the office"),
    (None, None, None),
    ("AB", "Lunch", "AB: Lunch"),
])
def test_remarks_filter_and_vendor_rule(vendor, remarks, expected):
    result = vision.parse_extraction_response(receipt(vendor=vendor, remarks=remarks, category="Coffee"))
    assert result.remarks == expected


def test_coffee_category_gives_meals_description():
    result = vision.parse_extraction_response(
        receipt(vendor="Fore Coffee", category="Coffee", remarks="Iced latte at Fore Coffee; paid BCA"))
    assert result.description == "Meals"


def test_category_alone_is_enough():
    result = vision.parse_extraction_response(
        '{"vendor": null, "date": null, "amount": null, "currency": null, "category": "coffee", '
        '"country_of_booking": null, "remarks": null}')
    assert result.category == "Coffee"
    assert (result.vendor, result.date, result.amount, result.currency,
            result.country_of_booking, result.remarks) == (None,) * 6


def test_missing_keys_other_than_category_give_none():
    result = vision.parse_extraction_response('{"category": " TAXI "}')
    assert result.category == "Taxi"
    assert (result.vendor, result.date, result.amount, result.currency) == (None,) * 4


def test_unknown_category_raises_invalid_category():
    with pytest.raises(vision.InvalidCategory, match="'Snacks'") as info:
        vision.parse_extraction_response(receipt(category="Snacks"))
    assert isinstance(info.value, vision.ExtractionError)
    assert str(info.value) == (
        f"Model returned category 'Snacks', which is not one of the template's fixed values: {lists.CATEGORIES}")


def test_not_json_raises_with_the_content():
    with pytest.raises(vision.ExtractionError) as info:
        vision.parse_extraction_response("not json at all")
    assert str(info.value) == "Model response was not valid JSON: 'not json at all'"


def test_fenced_json_block_parses():
    result = vision.parse_extraction_response('```json\n{"category": "Hotel", "vendor": "Inn"}\n```')
    assert result.category == "Hotel"
    assert result.vendor == "Inn"


@pytest.mark.parametrize("value, expected", [
    ("malaysia", "Malaysia"), (" HONG KONG ", "Hong Kong"), ("Brazil", None), (None, None),
])
def test_country_matches_case_insensitively(value, expected):
    result = vision.parse_extraction_response(receipt(category="Taxi", country_of_booking=value))
    assert result.country_of_booking == expected


def test_missing_country_gives_none():
    assert vision.parse_extraction_response(receipt(category="Taxi")).country_of_booking is None


def test_non_string_text_fields_give_none():
    result = vision.parse_extraction_response(
        receipt(category="Taxi", vendor=123, remarks=5, country_of_booking=7))
    assert (result.vendor, result.remarks, result.country_of_booking) == (None, None, None)


@pytest.mark.parametrize("value", [None, 7, ""])
def test_category_that_is_no_text_raises_invalid_category(value):
    with pytest.raises(vision.InvalidCategory):
        vision.parse_extraction_response(receipt(category=value))


def test_answer_without_category_is_not_an_extraction_error():
    with pytest.raises(Exception) as info:
        vision.parse_extraction_response('{"vendor": "x"}')
    assert not isinstance(info.value, vision.ExtractionError)


def test_as_dict_omits_the_raw_response():
    content = receipt(category="Taxi")
    result = vision.parse_extraction_response(content)
    assert result.raw_response == content
    assert "raw_response" not in result.as_dict()


def capture(monkeypatch, content=GOOD):
    seen = {}

    def fake_post(url, headers, json, timeout):
        seen.update(json=json, timeout=timeout)
        return answer(content)

    monkeypatch.setattr(vision.requests, "post", fake_post)
    return seen


def test_prompt_embeds_every_category_and_country_and_the_rules():
    assert repr(lists.CATEGORIES) in vision.PROMPT
    assert repr(lists.COUNTRIES_OF_BOOKING) in vision.PROMPT
    for value in lists.CATEGORIES + lists.COUNTRIES_OF_BOOKING:
        assert value in vision.PROMPT
    for rule in ("check-in", "Meal", "null", "80 characters", "country_of_booking", "category"):
        assert rule in vision.PROMPT


def test_one_image_sends_the_plain_prompt_with_a_60_second_timeout(monkeypatch):
    seen = capture(monkeypatch)
    vision.extract_receipt_images([("image/png", b"x")])
    parts = seen["json"]["messages"][0]["content"]
    assert parts[0] == {"type": "text", "text": vision.PROMPT}
    assert len(parts) == 2
    assert seen["timeout"] == 60
    assert seen["json"]["response_format"] == {"type": "json_object"}


def test_several_images_add_the_pages_suffix_in_page_order(monkeypatch):
    seen = capture(monkeypatch)
    vision.extract_receipt_images([("image/png", b"one"), ("image/png", b"two")])
    parts = seen["json"]["messages"][0]["content"]
    assert parts[0]["text"] == vision.PROMPT + " The 2 images are consecutive pages of this one receipt."
    assert [p["image_url"]["url"] for p in parts[1:]] == [
        "data:image/png;base64,b25l", "data:image/png;base64,dHdv"]


def test_no_image_is_an_extraction_error(monkeypatch):
    capture(monkeypatch)
    with pytest.raises(vision.ExtractionError, match="^No receipt image to read.$"):
        vision.extract_receipt_images([])


def test_missing_key_text_names_the_env_file(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(vision.ExtractionError) as info:
        vision.extract_receipt_images([("image/png", b"x")])
    assert str(info.value) == vision.MISSING_KEY == "GEMINI_API_KEY is not set. Add it to app/.env."


def test_other_request_failure_hides_the_key(monkeypatch):
    def boom(*args, **kwargs):
        raise requests.ReadTimeout("Bearer test-key")

    monkeypatch.setattr(vision.requests, "post", boom)
    with pytest.raises(vision.ExtractionError) as info:
        vision.extract_receipt_images([("image/png", b"x")])
    assert str(info.value).startswith("Gemini could not read the receipt: ")
    assert "test-key" not in str(info.value)


def test_error_status_uses_the_could_not_read_text(monkeypatch):
    monkeypatch.setattr(vision.requests, "post", lambda *a, **k: FakeResponse(
        status_code=500, body={"error": {"message": "internal"}}))
    with pytest.raises(vision.ExtractionError) as info:
        vision.extract_receipt_images([("image/png", b"x")])
    assert str(info.value) == "Gemini could not read the receipt: 500: internal"


def test_answer_without_content_uses_the_could_not_read_text(monkeypatch):
    monkeypatch.setattr(vision.requests, "post", lambda *a, **k: FakeResponse(body={}))
    with pytest.raises(vision.ExtractionError, match="^Gemini could not read the receipt: "):
        vision.extract_receipt_images([("image/png", b"x")])


def test_extracted_receipt_keeps_the_raw_answer(monkeypatch):
    capture(monkeypatch)
    assert vision.extract_receipt_images([("image/png", b"x")]).raw_response == GOOD
