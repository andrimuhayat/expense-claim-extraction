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

from lists import CATEGORIES, COUNTRIES_OF_BOOKING, description_for

load_dotenv(Path(__file__).parent / ".env")

DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
DEFAULT_MODEL = "gemini-3.5-flash"

PROMPT = (
    "You read one receipt image. Reply with strict JSON only, no markdown fences, with these keys: "
    '{"vendor": string, "date": "YYYY-MM-DD", "amount": number, "currency": "3-letter code", '
    '"category": string, "country_of_booking": string, "remarks": string}. '
    "amount is the total paid. "
    f"category is one value from this list, the single closest one: {CATEGORIES}. "
    "Never invent a new value. Always fill category, even when other fields are unreadable. "
    "Restaurant meals and food delivery orders are always the category Meal. "
    "For a hotel stay, date is the check-in date; when the receipt shows no stay dates, "
    "use the payment or booking date. "
    "country_of_booking is the receipt's country: the country of the vendor or venue the receipt comes from "
    "(its address or where it operates), never the payer's country or the country of the payment currency. "
    f"Use one value from this list, or null when none fits: {COUNTRIES_OF_BOOKING}. "
    "Use null for any other field the receipt does not show. "
    "remarks is one short natural phrase under 80 characters that says what the expense was and names the "
    "vendor, for example 'KLIA Ekspres train, KL Sentral to KLIA T1' or 'Lunch at O'Briens, KLIA airport'. "
    "Leave out payment method, card details, tax, VAT, service charges, totals, and receipt, booking or "
    "order numbers. State only what the receipt shows."
)

_FENCE_MARK = "```"

_REMARK_NOISE = re.compile(
    r"\b(card|visa|master ?card|amex|debit|credit|ending|paid|payment|cash|qris|gopay|ovo|grabpay|"
    r"virtual account|tax|vat|ppn|gst|sst|service (fee|charge)|incl|receipt|ref|reference|"
    r"booking (no|number|code|ref)|order (id|no|number)|invoice|transaction)\b|#|\d{6,}",
    re.IGNORECASE,
)


class ExtractionError(RuntimeError):
    """The receipt could not be read. The message is shown to the user."""


class InvalidCategory(ExtractionError):
    """The model answered with a category that is not in the template's list."""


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
        data.pop("raw_response")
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
        raise ExtractionError("GEMINI_API_KEY is not set. Add it to app/.env.")
    if not images:
        raise ExtractionError("No receipt image to read.")
    prompt = PROMPT
    if len(images) > 1:
        prompt += f" The {len(images)} images are consecutive pages of this one receipt."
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
        # The exception text can carry the API key, so only its type is shown.
        raise ExtractionError(f"Gemini could not read the receipt: {type(exc).__name__}") from exc
    if response.status_code != 200:
        raise ExtractionError(
            f"Gemini could not read the receipt: {response.status_code}: {_error_text(response)}")
    try:
        text = response.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ExtractionError("Gemini could not read the receipt: answer without content") from exc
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
    if text.startswith(_FENCE_MARK):
        text = text.strip("`").strip()
        if text[:4].lower() == "json":
            text = text[4:].strip()
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ExtractionError(f"Model response was not valid JSON: {content!r}") from exc

    raw_category = data["category"]
    wanted = str(raw_category).strip().casefold()
    category = next((c for c in CATEGORIES if c.casefold() == wanted), None)
    if category is None:
        raise InvalidCategory(
            f"Model returned category '{raw_category}', which is not one of the template's fixed values: "
            f"{CATEGORIES}")

    country = str(data.get("country_of_booking") or "").strip().casefold()
    country_of_booking = next((c for c in COUNTRIES_OF_BOOKING if c.casefold() == country), None)

    vendor = _text(data.get("vendor"))
    return ExtractedReceipt(
        vendor=vendor,
        date=data.get("date"),
        amount=data.get("amount"),
        currency=data.get("currency"),
        remarks=clean_remarks(data.get("remarks"), vendor),
        category=category,
        description=description_for(category),
        country_of_booking=country_of_booking,
        raw_response=content,
    )


def _norm(value: str) -> str:
    return value.lower().replace("\u2019", "'")


def clean_remarks(remarks: str | None, vendor: str | None) -> str | None:
    """Drops payment and reference noise, then makes sure the remark names the vendor."""
    text = remarks.strip() if isinstance(remarks, str) else ""
    result = ""
    if text:
        parts = [p.strip() for p in re.split(r";|,(?!\d)", text) if p.strip()]
        kept = [p for p in parts if not _REMARK_NOISE.search(p)]
        result = ", ".join(kept) if kept else text
    if not vendor:
        return result or None
    if not result:
        return vendor
    words = [w for w in re.findall(r"[\w']+", _norm(vendor)) if len(w) >= 3]
    first_word = words[0] if words else _norm(vendor)[:8]
    if first_word in _norm(result):
        return result
    return f"{vendor}: {result}"


def _text(value) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value or None
