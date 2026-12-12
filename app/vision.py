"""Receipt field extraction with Gemini.

Calls Gemini through its OpenAI-compatible chat completions endpoint with the
API key from app/.env. Only the receipt image and the prompt are sent.
"""
from __future__ import annotations

import base64
import json
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path

import requests
from dotenv import load_dotenv

import lists

load_dotenv(Path(__file__).parent / ".env")

DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
DEFAULT_MODEL = "gemini-3.5-flash"

MISSING_KEY_MESSAGE = "GEMINI_API_KEY is not set. Add it to app/.env."

_PROMPT = (
    "You read one receipt. Reply with strict JSON only, no markdown fences, with these keys: "
    '{"vendor": string, "date": "YYYY-MM-DD", "amount": number, "currency": "3-letter code", '
    '"category": string, "country_of_booking": string, "remarks": string}. '
    "amount is the total paid. "
    "category is one value from this list, the single closest one, never a new value, and always filled, "
    f"even when other fields are unreadable: {lists.CATEGORIES}. "
    "Restaurant meals and food delivery orders are always the category Meal. "
    "For a hotel stay, date is the check-in date; when the receipt shows no stay dates, "
    "the payment or booking date. "
    "country_of_booking is the receipt's country: the country of the vendor or venue the receipt comes from "
    "(its address or where it operates), never the payer's country or the country of the payment currency; "
    f"one value from this list, or null when none fits: {lists.COUNTRIES_OF_BOOKING}. "
    "Use null for a field the receipt does not show, except category. "
    "remarks is one short natural phrase under 80 characters that says what the expense was and names "
    "the vendor, for example \"KLIA Ekspres train, KL Sentral to KLIA T1\" or \"Lunch at O'Briens, KLIA airport\"; "
    "no payment method, card details, tax, VAT, service charges, totals, or receipt, booking or order numbers. "
    "State only what the receipt shows."
)

_REMARK_NOISE = re.compile(
    r"\b(card|visa|master ?card|amex|debit|credit|ending|paid|payment|cash|qris|gopay|ovo|grabpay|"
    r"virtual account|tax|vat|ppn|gst|sst|service (fee|charge)|incl|receipt|ref|reference|"
    r"booking (no|number|code|ref)|order (id|no|number)|invoice|transaction)\b|#|\d{6,}",
    re.IGNORECASE,
)


class ExtractionError(RuntimeError):
    """The receipt could not be read. The message is shown to the user."""


class InvalidCategory(ExtractionError):
    """The model named a category that is not in the template's list."""


@dataclass
class ExtractedReceipt:
    vendor: str | None
    # date, amount and currency are the model's JSON values as given.
    date: str | None
    amount: float | str | None
    currency: str | None
    remarks: str | None
    category: str | None = None
    description: str | None = None
    country_of_booking: str | None = None
    raw_response: str | None = None

    def as_dict(self) -> dict:
        """The skeleton's five fields."""
        return {k: getattr(self, k) for k in ("vendor", "date", "amount", "currency", "remarks")}

    def response_fields(self) -> dict:
        """Every field the extract endpoint returns: all but the raw reply."""
        fields = asdict(self)
        del fields["raw_response"]
        return fields


def settings() -> dict:
    """Read at call time so tests and a changed .env take effect."""
    return {
        "api_key": os.environ.get("GEMINI_API_KEY", "").strip(),
        "model": os.environ.get("GEMINI_MODEL", "").strip() or DEFAULT_MODEL,
        "base_url": (os.environ.get("GEMINI_BASE_URL", "").strip() or DEFAULT_BASE_URL).rstrip("/"),
    }


def extract_receipt_images(images: list[tuple[str, bytes]], timeout: int = 60) -> ExtractedReceipt:
    """Sends one receipt as one or more (media_type, bytes) images."""
    cfg = settings()
    if not cfg["api_key"]:
        raise ExtractionError(MISSING_KEY_MESSAGE)
    if not images:
        raise ExtractionError("No receipt image to read.")
    text = _PROMPT
    if len(images) > 1:
        text += f" The {len(images)} images are consecutive pages of this one receipt."
    content = [{"type": "text", "text": text}] + [
        {"type": "image_url",
         "image_url": {"url": f"data:{media_type};base64,{base64.b64encode(data).decode()}"}}
        for media_type, data in images
    ]
    payload = {
        "model": cfg["model"],
        "messages": [{"role": "user", "content": content}],
        "response_format": {"type": "json_object"},
    }
    # Error texts name only the exception type: the exception text can carry the key.
    try:
        response = requests.post(
            f"{cfg['base_url']}/chat/completions",
            headers={"Authorization": f"Bearer {cfg['api_key']}", "Content-Type": "application/json"},
            json=payload,
            timeout=timeout,
        )
    except requests.ConnectionError as exc:
        raise ExtractionError(f"Can't reach Gemini at {cfg['base_url']} ({type(exc).__name__}). "
                              "Check the network connection and press Retry.") from exc
    except requests.RequestException as exc:
        raise ExtractionError(f"Gemini could not read the receipt: {type(exc).__name__}") from exc
    if response.status_code != 200:
        raise ExtractionError(f"Gemini could not read the receipt: {response.status_code}: {_error_text(response)}")
    try:
        text = response.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ExtractionError("Gemini sent an answer without content.") from exc
    return parse_extraction_response(text)


def _error_text(response: requests.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:200]
    if isinstance(body, list) and body:
        body = body[0]
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, dict):
        return str(error.get("message", ""))[:200]
    return str(body)[:200]


def parse_extraction_response(content: str) -> ExtractedReceipt:
    """Pure parsing step: unit-tested without a network call."""
    text = (content or "").strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text[:4].lower() == "json":
            text = text[4:]
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ExtractionError(f"Model response was not valid JSON: {content!r}") from exc
    if not isinstance(data, dict):
        raise ExtractionError("Gemini's answer was not a JSON object.")

    # A reply without a category key is not caught: the request ends with status 500 (ticket RCP-1).
    category = _match(data["category"], lists.CATEGORIES)
    if category is None:
        raise InvalidCategory(f"Model returned category '{data['category']}', which is not one of "
                              f"the template's fixed values: {lists.CATEGORIES}")
    vendor = _text(data.get("vendor"))
    return ExtractedReceipt(
        vendor=vendor,
        date=data.get("date"),
        amount=data.get("amount"),
        currency=data.get("currency"),
        remarks=_vendor_named(vendor, _drop_noise(_text(data.get("remarks")))),
        category=category,
        description=lists.description_for(category),
        country_of_booking=_match(data.get("country_of_booking"), lists.COUNTRIES_OF_BOOKING),
        raw_response=content,
    )


def _text(value) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value or None


def _match(value, choices: list[str]) -> str | None:
    """The list's spelling of a value, compared case-insensitively after stripping."""
    if not isinstance(value, str):
        return None
    wanted = value.strip().lower()
    return next((choice for choice in choices if choice.lower() == wanted), None)


def _drop_noise(text: str | None) -> str | None:
    """Drops the parts that name payment, tax, totals or reference numbers."""
    if text is None:
        return None
    parts = [p.strip() for p in re.split(r";|,(?!\d)", text) if p.strip()]  # "Rp50,000" stays whole
    kept = [p for p in parts if not _REMARK_NOISE.search(p)]
    return ", ".join(kept) if kept else text.strip()


def _vendor_named(vendor: str | None, remarks: str | None) -> str | None:
    """Remarks that name the vendor; the vendor alone when there are no remarks."""
    if vendor is None or remarks is None:
        return remarks or vendor
    norm_vendor = vendor.lower().replace("’", "'")
    word = re.search(r"[\w']{3,}", norm_vendor)
    first_word = word.group() if word else norm_vendor[:8]
    if first_word in remarks.lower().replace("’", "'"):
        return remarks
    return f"{vendor}: {remarks}"
