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

PROMPT = (
    "You read one receipt. Reply with strict JSON only, no markdown fences, with these keys: "
    '{"vendor": string, "date": "YYYY-MM-DD", "amount": number, "currency": "3-letter code", '
    '"category": string, "country_of_booking": string, "remarks": string}. '
    "amount is the total paid. "
    f"category is one value from this list, the single closest one: {lists.CATEGORIES!r}. "
    "Never invent a new category value. Always fill category, even when other fields are unreadable. "
    "Restaurant meals and food delivery orders are always the category Meal. "
    "For a hotel stay, date is the check-in date; when the receipt shows no stay dates, "
    "use the payment or booking date. "
    "country_of_booking is the receipt's country: the country of the vendor or venue the receipt "
    "comes from (its address or where it operates), never the payer's country or the country of the "
    f"payment currency. It is one value from this list: {lists.COUNTRIES_OF_BOOKING!r}, or null when none fits. "
    "Use null for any field you cannot read, except category. "
    "remarks is one short natural phrase under 80 characters that says what the expense was and names "
    "the vendor, for example \"KLIA Ekspres train, KL Sentral to KLIA T1\" or "
    "\"Lunch at O'Briens, KLIA airport\". Leave out the payment method, card details, tax, VAT, "
    "service charges, totals, and receipt, booking or order numbers. "
    "State only what the receipt shows."
)
PAGES_SUFFIX = " The {n} images are consecutive pages of this one receipt."
MISSING_KEY = "GEMINI_API_KEY is not set. Add it to app/.env."
_COULD_NOT_READ = "Gemini could not read the receipt: "

_REMARK_NOISE = re.compile(
    r"\b(card|visa|master ?card|amex|debit|credit|ending|paid|payment|cash|qris|gopay|ovo|grabpay|"
    r"virtual account|tax|vat|ppn|gst|sst|service (fee|charge)|incl|receipt|ref|reference|"
    r"booking (no|number|code|ref)|order (id|no|number)|invoice|transaction)\b|#|\d{6,}",
    re.IGNORECASE,
)
_REMARK_SPLIT = re.compile(r";|,(?!\d)")  # "Rp50,000" stays whole
_WORD = re.compile(r"[\w']+")


class ExtractionError(RuntimeError):
    """The receipt could not be read. The message is shown to the user."""


class InvalidCategory(ExtractionError):
    """The model answered with a category outside the template's list."""


@dataclass
class ExtractedReceipt:
    vendor: str | None
    date: str | None
    amount: float | None
    currency: str | None
    remarks: str | None
    category: str | None = None
    description: str | None = None
    country_of_booking: str | None = None
    raw_response: str | None = None

    def as_dict(self) -> dict:
        data = asdict(self)
        del data["raw_response"]
        return data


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
        raise ExtractionError(MISSING_KEY)
    if not images:
        raise ExtractionError("No receipt image to read.")
    prompt = PROMPT + (PAGES_SUFFIX.format(n=len(images)) if len(images) > 1 else "")
    content = [{"type": "text", "text": prompt}] + [
        {"type": "image_url",
         "image_url": {"url": f"data:{media_type};base64,{base64.b64encode(data).decode()}"}}
        for media_type, data in images
    ]
    payload = {
        "model": cfg["model"],
        "messages": [{"role": "user", "content": content}],
        "response_format": {"type": "json_object"},
    }
    try:
        response = requests.post(
            f"{cfg['base_url']}/chat/completions",
            headers={"Authorization": f"Bearer {cfg['api_key']}", "Content-Type": "application/json"},
            json=payload,
            timeout=timeout,
        )
    except requests.ConnectionError as exc:
        raise ExtractionError(
            f"Can't reach Gemini at {cfg['base_url']}. Check the network connection and press Retry.") from exc
    except requests.RequestException as exc:
        # The exception text can carry the request headers, so only its type is shown.
        raise ExtractionError(f"{_COULD_NOT_READ}{type(exc).__name__}") from exc
    if response.status_code != 200:
        raise ExtractionError(f"{_COULD_NOT_READ}{response.status_code}: {_error_text(response)}")
    try:
        text = response.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ExtractionError(f"{_COULD_NOT_READ}the answer had no content.") from exc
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
    """Pure parsing step: unit-tested without a network call.

    A valid JSON answer that is no object, or an object without a "category" key,
    is left uncaught on purpose: the endpoint then answers 500.
    """
    text = (content or "").strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text[:4].lower() == "json":
            text = text[4:].strip()
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ExtractionError(f"Model response was not valid JSON: {content!r}") from exc

    category = _match(data["category"], lists.CATEGORIES)
    if category is None:
        raise InvalidCategory(
            f"Model returned category '{data['category']}', which is not one of the template's fixed values: "
            f"{lists.CATEGORIES}")
    vendor = _text(data.get("vendor"))
    return ExtractedReceipt(
        vendor=vendor,
        date=data.get("date"),
        amount=data.get("amount"),
        currency=data.get("currency"),
        remarks=_clean_remarks(vendor, _text(data.get("remarks"))),
        category=category,
        description=lists.description_for(category),
        country_of_booking=_match(data.get("country_of_booking"), lists.COUNTRIES_OF_BOOKING),
        raw_response=content,
    )


def _match(value, allowed: list[str]) -> str | None:
    """The list's spelling of a case-insensitive, stripped match, or None."""
    if not isinstance(value, str):
        return None
    wanted = value.strip().lower()
    return next((item for item in allowed if item.lower() == wanted), None)


def _clean_remarks(vendor: str | None, remarks: str | None) -> str | None:
    """Drops payment, tax and reference noise, then makes sure the vendor is named."""
    if remarks:
        parts = [p.strip() for p in _REMARK_SPLIT.split(remarks) if p.strip()]
        kept = [p for p in parts if not _REMARK_NOISE.search(p)]
        remarks = ", ".join(kept) if kept else remarks.strip()
    if not vendor:
        return remarks or None
    if not remarks:
        return vendor
    vendor_norm = vendor.lower().replace("\u2019", "'")
    first_word = next((w for w in _WORD.findall(vendor_norm) if len(w) >= 3), vendor_norm[:8])
    if first_word in remarks.lower().replace("\u2019", "'"):
        return remarks
    return f"{vendor}: {remarks}"

def _text(value) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value or None
