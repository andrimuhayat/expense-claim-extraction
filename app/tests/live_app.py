"""Page-test helpers: the app on a local port and a headless Chrome driving it.

The server runs in this process, so a test's monkeypatch of the model or the lists reaches it.
Nothing leaves 127.0.0.1: the model and Bank Indonesia stay stubbed by conftest.py.
"""
from __future__ import annotations

import json
import socket
import threading
import time

import pytest
import uvicorn
from playwright.sync_api import sync_playwright

import lists
import main
import vision

SHOP_REPLY = {"vendor": "Shop", "date": "2026-10-05", "amount": 12.5, "currency": "MYR", "category": "Meal",
              "description": "Meals", "country_of_booking": "Malaysia", "remarks": "Lunch at Shop"}
SYNTHETIC_LISTS = {"clients": ["Client A", "Client C"], "projects": ["Project A", "Project C"],
                   "validated_by": "Val Tan"}


@pytest.fixture(scope="session")
def live_url():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=port, log_level="warning",
                                           lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("the page-test server did not start")
        time.sleep(0.02)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(5)


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as playwright:
        chrome = playwright.chromium.launch(channel="chrome", headless=True)
        yield chrome
        chrome.close()


@pytest.fixture
def template_lists(monkeypatch):
    """Synthetic clients, projects and validator in place of the template's."""
    monkeypatch.setattr(lists, "template_lists", lambda: {k: (list(v) if isinstance(v, list) else v)
                                                          for k, v in SYNTHETIC_LISTS.items()})


FONT_HOSTS = ("fonts.googleapis.com", "fonts.gstatic.com")


def block_font_hosts(context):
    """The page's only requests off the local server are its Google Fonts; tests have no network."""
    for host in FONT_HOSTS:
        context.route(f"**://{host}/**", lambda route: route.abort())


@pytest.fixture
def page(browser, live_url, template_lists):
    context = browser.new_context()
    block_font_hosts(context)
    tab = context.new_page()
    errors = []
    tab.on("pageerror", lambda exc: errors.append(str(exc)))
    tab.set_default_timeout(5000)
    tab.goto(live_url + "/")
    yield tab
    context.close()
    assert errors == [], errors


class FakeGeminiResponse:
    status_code = 200
    text = ""

    def __init__(self, fields):
        self._fields = fields

    def json(self):
        return {"choices": [{"message": {"content": json.dumps(self._fields)}}]}


@pytest.fixture
def model(monkeypatch):
    """The model answers every receipt with SHOP_REPLY; tests may change `model["reply"]`."""
    state = {"reply": dict(SHOP_REPLY), "calls": 0}

    def answer(*args, **kwargs):
        state["calls"] += 1
        return FakeGeminiResponse(state["reply"])

    monkeypatch.setattr(vision.requests, "post", answer)
    return state
