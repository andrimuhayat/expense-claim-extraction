"""Receipt field extraction with Gemini.

Calls Gemini through its OpenAI-compatible chat completions endpoint with the
API key from app/.env. Only the receipt images and the prompt are sent.
"""
from __future__ import annotations

import base64
import json
import os
import re
from dataclasses import dataclass, fields
from pathlib import Path

import requests
from dotenv import load_dotenv

from lists import CATEGORIES, COUNTRIES_OF_BOOKING, description_for

load_dotenv(Path(__file__).parent / ".env")

DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
DEFAULT_MODEL = "gemini-3.5-flash"
MISSING_KEY = "GEMINI_API_KEY is not set. Add it to app/.env."

_PROMPT = (
    "You read one receipt. Reply with strict JSON only, no markdown fences, with these keys: "
    '{"vendor": string, "date": "YYYY-MM-DD", "amount": number, "currency": "3-letter code", '
    '"category": string, "country_of_booking": string, "remarks": string}. '
    "amount is the total paid. "
    f"category is exactly one value from this list, the single closest one: {CATEGORIES!r}. "
    "Never invent a new category. Always fill category, even when other fields are unreadable. "
    "Restaurant meals and food delivery orders are always the category `Meal`. "
    "For a hotel stay, date is the check-in date; when the receipt shows no stay dates, "
    "use the payment or booking date. "
    "country_of_booking is the receipt's country: the country of the vendor or venue the receipt "
    "comes from (its address or where it operates), never the payer's country or the country of "
    f"the payment currency. It is one value from this list: {COUNTRIES_OF_BOOKING!r}, "
    "or null when none fits. "
    "Use null for any field you cannot read, except category. "
    "remarks is one short natural phrase under 80 characters that says what the expense was and "
    "names the vendor, for example `KLIA Ekspres train, KL Sentral to KLIA T1` or "
    "`Lunch at O'Briens, KLIA airport`. Leave out the payment method, card details, tax, VAT, "
    "service charges, totals, and receipt, booking or order numbers. "
    "State only what the receipt shows."
)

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
    """The model returned a category outside the template's list."""


@dataclass
class ExtractedReceipt:
    vendor: str | None
    date: str | None
    amount: float | str | None
    currency: str | None
    category: str | None = None
    description: str | None = None
    country_of_booking: str | None = None
    remarks: str | None = None
    raw_response: str | None = None

    def as_dict(self) -> dict:
        """The fields the extract endpoint returns; the raw reply stays on the server."""
        return {f.name: getattr(self, f.name) for f in fields(self) if f.name != "raw_response"}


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
    prompt = _PROMPT
    if len(images) > 1:
        prompt += f" The {len(images)} images are consecutive pages of this one receipt."
    content = [{"type": "text", "text": prompt}] + [
        {"type": "image_url",
         "image_url": {"url": f"data:{media_type};base64,{base64.b64encode(data).decode()}"}}
        for media_type, data in images
    ]
    payload = {
        "model": cfg["model"],
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": content}],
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
        raise ExtractionError(_could_not_read(str(exc) or type(exc).__name__, cfg["api_key"])) from exc
    if response.status_code != 200:
        raise ExtractionError(_could_not_read(f"{response.status_code}: {_error_text(response)}", cfg["api_key"]))
    try:
        text = response.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ExtractionError(_could_not_read("the answer had no content.", cfg["api_key"])) from exc
    return parse_extraction_response(text)


def _could_not_read(error: str, api_key: str) -> str:
    """The user-facing text for a failed request. The key never appears in it."""
    return f"Gemini could not read the receipt: {error}".replace(api_key, "***")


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

    Valid JSON that is no object, or an object without a category key, is not caught here.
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

    category = _match(data["category"], CATEGORIES)
    if category is None:
        raise InvalidCategory(
            f"Model returned category '{data['category']}', which is not one of the template's fixed values: "
            f"{CATEGORIES}")

    vendor = _text(data.get("vendor"))
    return ExtractedReceipt(
        vendor=vendor,
        date=data.get("date"),
        amount=data.get("amount"),
        currency=data.get("currency"),
        category=category,
        description=description_for(category),
        country_of_booking=_match(data.get("country_of_booking"), COUNTRIES_OF_BOOKING),
        remarks=_remarks(vendor, data.get("remarks")),
        raw_response=content,
    )


def _match(value, allowed: list[str]) -> str | None:
    """The allowed value equal to value, ignoring case and outer spaces, in the list's spelling."""
    if value is None:
        return None
    wanted = str(value).strip().lower()
    return next((item for item in allowed if item.lower() == wanted), None)


def _text(value) -> str | None:
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def _remarks(vendor: str | None, value) -> str | None:
    """Drops payment, tax and reference noise, then makes sure the vendor is named."""
    text = str(value) if value is not None else ""
    parts = [p.strip() for p in _REMARK_SPLIT.split(text) if p.strip()]
    kept = [p for p in parts if not _REMARK_NOISE.search(p)]
    remarks = ", ".join(kept) if kept else text.strip()

    if not remarks:
        return vendor
    if not vendor:
        return remarks
    if _first_word(vendor) in _fold(remarks):
        return remarks
    return f"{vendor}: {remarks}"


def _fold(text: str) -> str:
    return text.lower().replace("’", "'")


def _first_word(vendor: str) -> str:
    folded = _fold(vendor)
    return next((word for word in _WORD.findall(folded) if len(word) >= 3), folded[:8])
