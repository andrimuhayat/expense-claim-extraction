"""Drives the claim page in headless Chromium with every request answered in the test.

The page loads from http://127.0.0.1/ but no socket is opened: page.route answers each
request from TestClient(main.app) or from a stub, and aborts everything else.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import Page, Route, sync_playwright

import bi_rates
import main

SHOP = {"vendor": "Shop", "date": "2026-10-05", "amount": 12.5, "currency": "MYR", "category": "Meal",
        "description": "Meals", "country_of_booking": "Malaysia", "remarks": "Lunch at Shop"}
RATES = {("MYR", 2026, 10): 4488.46, ("SGD", 2026, 10): 14257.56}
LIST_PATHS = ("/api/categories", "/api/chargeable-options", "/api/countries", "/api/lists")
ORIGIN = "http://127.0.0.1"


_SHARED: dict = {}


@pytest.fixture(scope="session")
def browser():
    # Each test module that imports this fixture gets its own copy; they share one Playwright.
    owner = "pw" not in _SHARED
    if owner:
        _SHARED["pw"] = sync_playwright().start()
        _SHARED["browser"] = None
        for options in ({}, {"channel": "chrome"}):
            try:
                _SHARED["browser"] = _SHARED["pw"].chromium.launch(**options)
                break
            except Exception:
                continue
        if _SHARED["browser"] is None:
            _SHARED["pw"].stop()
    if _SHARED["browser"] is None:
        pytest.skip("no Chromium for the page tests: run .venv/bin/python3 -m playwright install chromium")
    yield _SHARED["browser"]
    if owner:
        _SHARED["browser"].close()
        _SHARED.pop("pw").stop()


def _json(route: Route, status: int, body) -> None:
    route.fulfill(status=status, content_type="application/json", body=json.dumps(body))


@dataclass
class ClaimPage:
    page: Page
    extract_calls: list[int] = field(default_factory=list)
    rate_calls: list[tuple[str, int, int]] = field(default_factory=list)
    held_extracts: list[Route] = field(default_factory=list)
    held_rates: list[tuple[Route, tuple[str, int, int]]] = field(default_factory=list)
    held_lists: list[tuple[Route, str]] = field(default_factory=list)
    claims_calls: list[dict] = field(default_factory=list)
    held_claims: list[Route] = field(default_factory=list)
    claims: object = None
    rates: dict = field(default_factory=dict)
    served: dict = field(default_factory=dict)
    client: TestClient | None = None

    def choose(self, *files) -> None:
        self.page.set_input_files("#fileInput", list(files))

    def add_receipts(self, n: int) -> None:
        self.choose(*[{"name": f"r{i}.png", "mimeType": "image/png", "buffer": f"receipt-{i}".encode()}
                      for i in range(n)])
        self.page.locator("#sheet tr.receipt").nth(n - 1).wait_for()

    def release_extract(self, i: int, status: int = 200, body=SHOP) -> None:
        _json(self.held_extracts[i], status, body)

    def answer_rate(self, route: Route, key) -> None:
        if key[0] not in bi_rates.SUPPORTED_CURRENCIES:
            # The real app answers an unsupported currency (INR) with 422 before any network call.
            response = self.client.get("/api/rates?" + urlparse(route.request.url).query)
            return _json(route, response.status_code, response.json())
        if key in self.rates:
            _json(route, 200, {"currency": key[0], "year": key[1], "month": key[2], "sell_rate_idr": self.rates[key],
                                  "days": 22})
        else:
            _json(route, 502, {"detail": "no rate"})

    def release_rates(self) -> None:
        held, self.held_rates[:] = list(self.held_rates), []
        for route, key in held:
            self.answer_rate(route, key)

    def answer_claims(self, route: Route) -> None:
        if self.claims == "abort":
            return route.abort()
        if self.claims is not None:
            return _json(route, *self.claims)
        resp = self.client.post("/api/claims", content=route.request.post_data_buffer,
                                headers={"content-type": "application/json"})
        route.fulfill(status=resp.status_code, headers=dict(resp.headers), body=resp.content)

    def release_claims(self) -> None:
        held, self.held_claims[:] = list(self.held_claims), []
        for route in held:
            self.answer_claims(route)

    def release_lists(self) -> None:
        held, self.held_lists[:] = list(self.held_lists), []
        for route, path in held:
            _json(route, 200, self.served[path])


@pytest.fixture
def claim_page(browser):
    contexts = []

    def open_claim_page(*, extract=SHOP, rates=RATES, fail_lists=(), hold_extract=False, hold_rates=False,
                        hold_lists=False, claims=None, hold_claims=False) -> ClaimPage:
        client = TestClient(main.app, base_url=ORIGIN)
        html = client.get("/").text
        served = {path: client.get(path).json() for path in LIST_PATHS}
        context = browser.new_context()
        context.set_default_timeout(5000)
        contexts.append(context)
        cp = ClaimPage(page=context.new_page(), rates=dict(rates), served=served, client=client, claims=claims)

        def handle(route: Route) -> None:
            url = urlparse(route.request.url)
            if url.netloc != "127.0.0.1":
                return route.abort()
            if url.path == "/":
                return route.fulfill(status=200, content_type="text/html", body=html)
            if url.path == "/api/health":
                return _json(route, 200, {"status": "ok", "model": "test-model", "gemini_key_set": True})
            if url.path in LIST_PATHS:
                if url.path in fail_lists:
                    return _json(route, 500, {"detail": "boom"})
                if hold_lists:
                    return cp.held_lists.append((route, url.path))
                return _json(route, 200, served[url.path])
            if url.path == "/api/extract":
                i = len(cp.extract_calls)
                cp.extract_calls.append(i)
                if hold_extract:
                    return cp.held_extracts.append(route)
                status, body = extract(i) if callable(extract) else (200, extract)
                return _json(route, status, body)
            if url.path == "/api/rates":
                q = parse_qs(url.query)
                key = (q["currency"][0], int(q["year"][0]), int(q["month"][0]))
                cp.rate_calls.append(key)
                if hold_rates:
                    return cp.held_rates.append((route, key))
                return cp.answer_rate(route, key)
            if url.path == "/api/claims":
                cp.claims_calls.append(json.loads(route.request.post_data))
                if hold_claims:
                    return cp.held_claims.append(route)
                return cp.answer_claims(route)
            return route.abort()

        cp.page.route("**/*", handle)
        cp.page.goto(ORIGIN + "/")
        return cp

    yield open_claim_page
    for context in contexts:
        context.close()

