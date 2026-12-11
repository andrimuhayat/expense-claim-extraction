"""Keeps every test away from the network and from the real uploads folder."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Page-test fixtures (live server, headless Chrome, stubbed model), shared by every page test.
pytest_plugins = ["live_app"]


@pytest.fixture(autouse=True)
def _offline(monkeypatch, tmp_path):
    import main
    import vision

    def no_network(*args, **kwargs):
        raise AssertionError("a test tried to call the network")

    monkeypatch.setattr(vision.requests, "post", no_network)
    monkeypatch.setattr(main, "UPLOADS_DIR", tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_BASE_URL", raising=False)


@pytest.fixture(autouse=True)
def _no_bank_indonesia(monkeypatch):
    """No test reaches the Bank Indonesia page; each test starts with an empty memory cache."""
    import bi_rates

    def no_page(*args, **kwargs):
        raise AssertionError("a test tried to read the Bank Indonesia page")

    monkeypatch.setattr(bi_rates, "fetch_daily_sell_rates", no_page)
    monkeypatch.setattr(bi_rates, "_memory", {})
