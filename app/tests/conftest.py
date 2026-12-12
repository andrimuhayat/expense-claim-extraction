"""Keeps every test away from the network and from the real uploads folder."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def _offline(monkeypatch, tmp_path):
    import vision
    from api import receipts

    def no_network(*args, **kwargs):
        raise AssertionError("a test tried to call the network")

    monkeypatch.setattr(vision.requests, "post", no_network)
    monkeypatch.setattr(receipts, "UPLOADS_DIR", tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_BASE_URL", raising=False)


@pytest.fixture(autouse=True)
def _no_bank_indonesia(monkeypatch):
    import bi_rates

    def no_page(*args, **kwargs):
        pytest.fail("a test tried to reach Bank Indonesia's page")

    monkeypatch.setattr(bi_rates, "fetch_daily_sell_rates", no_page)
    monkeypatch.setattr(bi_rates, "_memory_cache", {})
