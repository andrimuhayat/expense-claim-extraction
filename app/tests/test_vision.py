import json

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


GOOD = '{"vendor": "Kopi Satu", "date": "2026-10-03", "amount": 18.5, "currency": "myr", "category": "Coffee", "remarks": "Coffee at Kopi Satu"}'


def test_parse_reads_the_five_fields():
    result = vision.parse_extraction_response(GOOD)
    assert result.as_dict() == {
        "vendor": "Kopi Satu", "date": "2026-10-03", "amount": 18.5, "currency": "myr",
        "remarks": "Coffee at Kopi Satu",
    }


def test_parse_accepts_a_fenced_answer():
    assert vision.parse_extraction_response(f"```json\n{GOOD}\n```").vendor == "Kopi Satu"


def test_parse_turns_bad_values_into_none():
    result = vision.parse_extraction_response(
        '{"vendor": " ", "date": "3 Oct 2026", "amount": "1,250.00", "currency": null, "category": "Coffee", "remarks": null}')
    assert result.as_dict() == {"vendor": None, "date": "3 Oct 2026", "amount": "1,250.00", "currency": None, "remarks": None}


@pytest.mark.parametrize("content", ["not json", "[1, 2]", ""])
def test_parse_refuses_an_answer_that_is_no_json_object(content):
    with pytest.raises(vision.ExtractionError):
        vision.parse_extraction_response(content)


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
    assert "ConnectionError" in str(info.value)


def reply(**fields):
    base = {"vendor": None, "date": None, "amount": None, "currency": None,
            "category": "Meal", "country_of_booking": None, "remarks": None}
    return json.dumps({**base, **fields})


def test_parse_maps_category_to_description_and_drops_payment_details():
    r = vision.parse_extraction_response(
        '{"vendor": "KLIA Ekspres", "date": "2026-10-22", "amount": 55, "currency": "MYR", '
        '"category": "Transportation fee", "remarks": "Airport train, KL Sentral to Terminal 1; paid by card 5540"}')
    assert (r.category, r.description, r.remarks) == (
        "Transportation fee", "Transport", "KLIA Ekspres: Airport train, KL Sentral to Terminal 1")


@pytest.mark.parametrize("vendor, category, remarks, expected", [
    ("Traveloka", "Flight",
     "Traveloka: flights JKT-SIN 5 Oct and SIN-JKT 9 Oct, Rp50,000 service fee incl. PPN, "
     "paid Bank Virtual Account, receipt #1234567890123456789",
     "Traveloka: flights JKT-SIN 5 Oct and SIN-JKT 9 Oct"),
    ("Massuro T3I 02", "Meal", "Nasi goreng at Massuro, Soekarno-Hatta Terminal 3",
     "Nasi goreng at Massuro, Soekarno-Hatta Terminal 3"),
    ("Fore Coffee", "Coffee", "Iced latte at Fore Coffee; paid BCA", "Iced latte at Fore Coffee"),
    ("O'Briens", "Meal", "Lunch at O'Briens, KLIA airport", "Lunch at O'Briens, KLIA airport"),
])
def test_remarks_drop_noise_and_keep_the_vendor_named(vendor, category, remarks, expected):
    assert vision.parse_extraction_response(reply(vendor=vendor, category=category, remarks=remarks)).remarks == expected


def test_coffee_category_gives_meals_description():
    assert vision.parse_extraction_response(reply(vendor="Fore Coffee", category="Coffee")).description == "Meals"


@pytest.mark.parametrize("vendor, remarks, expected", [
    ("Kopi Satu", None, "Kopi Satu"),
    (None, "Taxi to the office", "Taxi to the office"),
    (None, None, None),
    ("O’Briens", "Lunch at O'Briens, KLIA airport", "Lunch at O'Briens, KLIA airport"),
    ("7-11", "Snacks for the team", "7-11: Snacks for the team"),
])
def test_vendor_rule_fills_or_prefixes_remarks(vendor, remarks, expected):
    assert vision.parse_extraction_response(reply(vendor=vendor, remarks=remarks)).remarks == expected


def test_category_matches_case_insensitively_and_null_fields_stay_none():
    r = vision.parse_extraction_response(reply(category="coffee"))
    assert r.category == "Coffee"
    assert (r.vendor, r.date, r.amount, r.currency, r.country_of_booking, r.remarks) == (None,) * 6


def test_padded_category_returns_the_list_spelling():
    assert vision.parse_extraction_response(reply(category=" hotel ")).category == "Hotel"


@pytest.mark.parametrize("value, shown", [("Snacks", "Snacks"), (None, "None")])
def test_category_outside_the_template_raises_invalid_category(value, shown):
    with pytest.raises(vision.InvalidCategory) as info:
        vision.parse_extraction_response(reply(category=value))
    assert isinstance(info.value, vision.ExtractionError)
    assert str(info.value) == (
        f"Model returned category '{shown}', which is not one of the template's fixed values: {lists.CATEGORIES}")


def test_reply_without_a_category_key_is_not_handled():
    with pytest.raises(KeyError):
        vision.parse_extraction_response('{"vendor": "Kopi Satu"}')


def test_date_amount_and_currency_pass_through_as_given():
    r = vision.parse_extraction_response(reply(date="3 Oct 2026", amount="1,250.00", currency="myr"))
    assert (r.date, r.amount, r.currency) == ("3 Oct 2026", "1,250.00", "myr")
    missing = vision.parse_extraction_response('{"category": "Taxi"}')
    assert (missing.date, missing.amount, missing.currency) == (None, None, None)


def test_reply_that_is_not_json_quotes_the_reply():
    with pytest.raises(vision.ExtractionError, match=r"^Model response was not valid JSON: 'not json at all'$"):
        vision.parse_extraction_response("not json at all")


def test_reply_in_a_json_fence_parses():
    assert vision.parse_extraction_response(f"```json\n{reply(category='Taxi')}\n```").category == "Taxi"


@pytest.mark.parametrize("given, expected", [("malaysia", "Malaysia"), ("Brazil", None), (None, None)])
def test_country_of_booking_matches_the_list(given, expected):
    assert vision.parse_extraction_response(reply(country_of_booking=given)).country_of_booking == expected


def test_response_fields_carry_the_new_fields_but_not_the_raw_reply():
    text = reply(category="Hotel", country_of_booking="Singapore")
    r = vision.parse_extraction_response(text)
    assert r.raw_response == text
    assert list(r.response_fields()) == [
        "vendor", "date", "amount", "currency", "remarks", "category", "description", "country_of_booking"]
    assert list(r.as_dict()) == ["vendor", "date", "amount", "currency", "remarks"]


def test_prompt_embeds_the_category_and_country_lists():
    for value in lists.CATEGORIES + lists.COUNTRIES_OF_BOOKING:
        assert value in vision._PROMPT
    assert str(lists.CATEGORIES) in vision._PROMPT
    assert str(lists.COUNTRIES_OF_BOOKING) in vision._PROMPT
    for phrase in ("country_of_booking", "category", "check-in", "Meal"):
        assert phrase in vision._PROMPT


def test_missing_key_message_points_to_app_env(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(vision.ExtractionError) as info:
        vision.extract_receipt_images([("image/png", b"x")])
    assert str(info.value) == vision.MISSING_KEY_MESSAGE == "GEMINI_API_KEY is not set. Add it to app/.env."


def raising(exc):
    def post(*args, **kwargs):
        raise exc
    return post


def test_unreachable_gemini_names_the_endpoint_and_retry(monkeypatch):
    monkeypatch.setattr(vision.requests, "post", raising(requests.ConnectionError("Bearer test-key refused")))
    with pytest.raises(vision.ExtractionError) as info:
        vision.extract_receipt_images([("image/png", b"x")])
    assert str(info.value) == ("Can't reach Gemini at https://generativelanguage.googleapis.com/v1beta/openai "
                               "(ConnectionError). Check the network connection and press Retry.")


def test_gemini_error_status_reads_as_could_not_read(monkeypatch):
    monkeypatch.setattr(vision.requests, "post", lambda *a, **k: FakeResponse(
        status_code=400, body=[{"error": {"message": "API key not valid."}}]))
    with pytest.raises(vision.ExtractionError) as info:
        vision.extract_receipt_images([("image/png", b"x")])
    assert str(info.value) == "Gemini could not read the receipt: 400: API key not valid."


def test_other_request_failure_names_only_its_type(monkeypatch):
    monkeypatch.setattr(vision.requests, "post", raising(requests.ReadTimeout("Bearer test-key slow")))
    with pytest.raises(vision.ExtractionError) as info:
        vision.extract_receipt_images([("image/png", b"x")])
    assert str(info.value) == "Gemini could not read the receipt: ReadTimeout"


def test_several_images_are_announced_as_pages_of_one_receipt(monkeypatch):
    seen = {}

    def fake_post(url, headers, json, timeout):
        seen.update(parts=json["messages"][0]["content"])
        return answer(reply(category="Hotel"))

    monkeypatch.setattr(vision.requests, "post", fake_post)
    vision.extract_receipt_images([("image/png", b"p1"), ("image/png", b"p2")])
    assert seen["parts"][0]["text"] == vision._PROMPT + " The 2 images are consecutive pages of this one receipt."
    assert len(seen["parts"]) == 3
    vision.extract_receipt_images([("image/png", b"p1")])
    assert seen["parts"][0]["text"] == vision._PROMPT


def test_an_empty_image_list_is_refused():
    with pytest.raises(vision.ExtractionError, match=r"^No receipt image to read\.$"):
        vision.extract_receipt_images([])
