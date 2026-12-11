from datetime import date

import pytest
from fastapi.testclient import TestClient

import bi_rates
import main

client = TestClient(main.app, base_url="http://127.0.0.1")


@pytest.fixture(autouse=True)
def _december(monkeypatch):
    monkeypatch.setattr(bi_rates, "today", lambda: date(2026, 12, 11))


@pytest.fixture
def recorder(monkeypatch):
    calls = []
    monkeypatch.setattr(bi_rates, "daily_sell_rates", lambda *a, **k: calls.append(a))
    return calls


def test_rates_returns_the_highest_sell_rate_of_a_closed_month():
    r = client.get("/api/rates", params={"currency": "sgd", "year": 2026, "month": 9})
    assert r.status_code == 200
    assert r.json() == {"currency": "SGD", "year": 2026, "month": 9, "sell_rate_idr": 14143.4, "days": 22,
                        "basis": "Bank Indonesia Kurs Transaksi, Sell, highest daily rate in the claim month",
                        "rule": "max"}


def test_rates_accepts_the_rm_alias():
    body = client.get("/api/rates", params={"currency": "RM", "year": 2026, "month": 10}).json()
    assert body["currency"] == "MYR" and body["sell_rate_idr"] == 4488.46


@pytest.mark.parametrize("currency", ["IDR", "idr", "Idr"])
def test_rates_for_idr_is_one_without_a_lookup(recorder, currency):
    r = client.get("/api/rates", params={"currency": currency, "year": 2026, "month": 9})
    assert r.status_code == 200
    assert r.json() == {"currency": "IDR", "year": 2026, "month": 9, "sell_rate_idr": 1.0, "days": None,
                        "basis": bi_rates.RATE_RULE_TEXT["max"], "rule": "max"}
    assert recorder == []


def test_rates_for_inr_is_422_naming_inr():
    r = client.get("/api/rates", params={"currency": "INR", "year": 2026, "month": 9})
    assert r.status_code == 422
    assert r.json()["detail"] == "Bank Indonesia Kurs Transaksi does not quote 'INR'; enter its rate manually."


def test_rates_page_failure_is_502_with_the_currency_as_given(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(bi_rates, "daily_sell_rates", boom)
    r = client.get("/api/rates", params={"currency": "sgd", "year": 2026, "month": 9})
    assert r.status_code == 502
    assert r.json()["detail"] == "Could not read Bank Indonesia's sgd rate for 2026-09: boom"


@pytest.mark.parametrize("month", [0, 13])
def test_rates_refuses_a_month_outside_1_to_12(recorder, month):
    r = client.get("/api/rates", params={"currency": "SGD", "year": 2026, "month": month})
    assert r.status_code == 422
    assert recorder == []
