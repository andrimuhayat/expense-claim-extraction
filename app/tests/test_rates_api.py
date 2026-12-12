import pytest
from fastapi.testclient import TestClient

import bi_rates
import main

client = TestClient(main.app, base_url="http://127.0.0.1")
BASIS = "Bank Indonesia Kurs Transaksi, Sell, highest daily rate in the claim month"


@pytest.fixture
def no_lookup(monkeypatch):
    def refuse(*args, **kwargs):
        pytest.fail("daily_sell_rates was called")

    monkeypatch.setattr(bi_rates, "daily_sell_rates", refuse)


def test_rates_serve_the_highest_sell_rate_of_the_month():
    r = client.get("/api/rates", params={"currency": "sgd", "year": 2026, "month": 9})
    assert r.status_code == 200
    assert r.json() == {"currency": "SGD", "year": 2026, "month": 9, "sell_rate_idr": 14143.4,
                        "days": 22, "basis": BASIS, "rule": "max"}
    assert client.get("/api/rates", params={"currency": "RM", "year": 2026, "month": 9}).json()["currency"] == "MYR"


@pytest.mark.parametrize("currency", ["IDR", "idr"])
def test_idr_rate_is_one_without_a_lookup(no_lookup, currency):
    r = client.get("/api/rates", params={"currency": currency, "year": 2026, "month": 9})
    assert r.status_code == 200
    assert r.json() == {"currency": "IDR", "year": 2026, "month": 9, "sell_rate_idr": 1.0,
                        "days": None, "basis": BASIS, "rule": "max"}


def test_unsupported_currency_is_422_naming_it(no_lookup):
    r = client.get("/api/rates", params={"currency": "INR", "year": 2026, "month": 9})
    assert r.status_code == 422
    assert r.json()["detail"] == "Bank Indonesia Kurs Transaksi does not quote 'INR'; enter its rate manually."


def test_a_failed_read_is_502_with_the_reason(monkeypatch):
    def fail(code, year, month):
        raise RuntimeError("page down")

    monkeypatch.setattr(bi_rates, "daily_sell_rates", fail)
    r = client.get("/api/rates", params={"currency": "sgd", "year": 2026, "month": 9})
    assert r.status_code == 502
    assert r.json()["detail"] == "Could not read Bank Indonesia's sgd rate for 2026-09: page down"


@pytest.mark.parametrize("month", [0, 13])
def test_month_outside_1_to_12_is_422_without_a_lookup(no_lookup, month):
    r = client.get("/api/rates", params={"currency": "SGD", "year": 2026, "month": month})
    assert r.status_code == 422
