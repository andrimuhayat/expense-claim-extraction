from fastapi.testclient import TestClient

import bi_rates
import main

client = TestClient(main.app, base_url="http://127.0.0.1")
BASIS = "Bank Indonesia Kurs Transaksi, Sell, highest daily rate in the claim month"


def test_rates_returns_the_highest_sgd_sell_rate_of_the_month():
    response = client.get("/api/rates", params={"currency": "sgd", "year": 2026, "month": 9})
    assert response.status_code == 200
    assert response.json() == {"currency": "SGD", "year": 2026, "month": 9, "sell_rate_idr": 14143.4,
                               "days": 22, "basis": BASIS, "rule": "max"}


def test_rates_normalizes_an_alias():
    response = client.get("/api/rates", params={"currency": "RM", "year": 2026, "month": 9})
    assert response.status_code == 200
    assert response.json()["currency"] == "MYR"
    assert response.json()["sell_rate_idr"] == 4436.59


def test_rates_for_idr_is_one_without_a_lookup(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("IDR needs no lookup")

    monkeypatch.setattr(bi_rates, "daily_sell_rates", refuse)
    response = client.get("/api/rates", params={"currency": "idr", "year": 2026, "month": 9})
    assert response.status_code == 200
    assert response.json() == {"currency": "IDR", "year": 2026, "month": 9, "sell_rate_idr": 1.0,
                               "days": None, "basis": BASIS, "rule": "max"}


def test_rates_for_an_unsupported_currency_is_422():
    response = client.get("/api/rates", params={"currency": "INR", "year": 2026, "month": 9})
    assert response.status_code == 422
    assert response.json()["detail"] == "Bank Indonesia Kurs Transaksi does not quote 'INR'; enter its rate manually."


def test_rates_for_a_failed_page_read_is_502(monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("browser crashed")

    monkeypatch.setattr(bi_rates, "daily_sell_rates", fail)
    response = client.get("/api/rates", params={"currency": "usd", "year": 2026, "month": 11})
    assert response.status_code == 502
    assert response.json()["detail"] == "Could not read Bank Indonesia's usd rate for 2026-11: browser crashed"
