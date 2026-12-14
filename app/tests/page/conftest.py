"""Page tests: the real app on 127.0.0.1 in this process, driven in the installed Google Chrome (ADR 0004)."""
import json
import socket
import threading
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright

import bi_rates
import lists
import main
import vision
from api import receipts

MODEL_REPLY = {"vendor": "Shop", "date": "2026-10-05", "amount": 12.5, "currency": "MYR", "category": "Meal",
               "description": "Meals", "country_of_booking": "Malaysia", "remarks": "Lunch at Shop"}
SAMPLE_FILES = sorted((Path(__file__).resolve().parents[3] / "samples").glob("receipt-0*"))


def _no_network(*args, **kwargs):
    raise RuntimeError("page tests never call the network")


@pytest.fixture(scope="module", autouse=True)
def server_offline(tmp_path_factory):
    """Outlives each test's own patches, so a request the server still runs stays offline."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(vision.requests, "post", _no_network)
        mp.setattr(bi_rates, "fetch_daily_sell_rates", _no_network)
        mp.setattr(receipts, "UPLOADS_DIR", tmp_path_factory.mktemp("uploads"))
        mp.setenv("GEMINI_API_KEY", "test-key")
        yield


@pytest.fixture(scope="module")
def app_url(server_offline):
    # The socket listens before the thread starts, so the browser's first request just queues.
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen()
    server = uvicorn.Server(uvicorn.Config(main.app, log_level="warning", lifespan="off", loop="asyncio"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{sock.getsockname()[1]}"
    server.should_exit = True
    thread.join(10)


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        try:
            chrome = p.chromium.launch(channel="chrome", headless=True)
        except Exception as exc:
            pytest.fail("The page tests drive the installed Google Chrome (ADR 0004). "
                        f"Install Google Chrome, then run make setup. ({type(exc).__name__})")
        yield chrome
        chrome.close()


@pytest.fixture
def page(browser, app_url):
    context = browser.new_context(base_url=app_url)
    context.route(lambda url: url.startswith(("https://fonts.googleapis.com/", "https://fonts.gstatic.com/")), lambda route: route.abort())
    yield context.new_page()
    context.close()


@pytest.fixture(autouse=True)
def fixed_clock_and_lists(monkeypatch):
    monkeypatch.setattr(bi_rates, "today", lambda: date(2026, 12, 13))
    monkeypatch.setattr(lists, "template_lists",
                        lambda: lists.TemplateLists(("Client A", "Client C"), ("Project A", "Project C"), "Val Checker"))


@pytest.fixture
def claim_page(page):
    page.goto("/")
    expect(page.locator("body")).to_have_attribute("data-lists", "ready")
    return page


class Hold:
    """Holds the browser's requests that match a pattern until release()."""

    def __init__(self, page, pattern):
        self.holding, self.routes = True, []
        page.route(pattern, self._handle)

    def _handle(self, route):
        if self.holding:
            self.routes.append(route)
        else:
            route.continue_()

    def release(self):
        self.holding = False
        for route in self.routes:
            route.continue_()
        self.routes.clear()


@pytest.fixture
def hold(page):
    return lambda pattern: Hold(page, pattern)


@pytest.fixture
def model(monkeypatch):
    """The model's reply to every receipt, or the error it raises when error is set."""
    stub = SimpleNamespace(reply=dict(MODEL_REPLY), error=None)

    def read(images, timeout=60):
        if stub.error:
            raise vision.ExtractionError(stub.error)
        return vision.parse_extraction_response(json.dumps(stub.reply))

    monkeypatch.setattr(vision, "extract_receipt_images", read)
    return stub


@pytest.fixture
def add_samples(claim_page, model):
    """Adds sample receipts one at a time, so row No. N is always sample N."""
    rows = claim_page.locator("tr.receipt")

    def add(n):
        for _ in range(n):
            count = rows.count()
            claim_page.set_input_files("#fileInput", SAMPLE_FILES[count % len(SAMPLE_FILES)])
            expect(rows).to_have_count(count + 1)

    return add
