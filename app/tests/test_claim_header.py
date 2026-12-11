"""RCP-3 part A: the claim header form and the Sign-off panel."""
from fastapi.testclient import TestClient
from playwright.sync_api import expect

import main
from page_harness import browser, claim_page  # noqa: F401


def test_reimburse_in_follows_office(claim_page):
    p = claim_page().page
    expect(p.locator("h1")).to_have_text("Expense Claim")
    expect(p.locator("#office")).to_have_value("ID")
    expect(p.locator("#payout_currency")).to_have_value("IDR")
    p.select_option("#office", "MY")
    expect(p.locator("#payout_currency")).to_have_value("MYR")
    p.select_option("#office", "SG")
    expect(p.locator("#payout_currency")).to_have_value("SGD")
    p.select_option("#payout_currency", "USD")
    p.select_option("#office", "ID")
    expect(p.locator("#payout_currency")).to_have_value("IDR")


def test_reimburse_in_lists_15_currencies_in_order(claim_page):
    p = claim_page().page
    expect(p.locator("#payout_currency option")).to_have_text(
        ["SGD", "IDR", "MYR", "USD", "EUR", "GBP", "AUD", "JPY", "CNY", "HKD", "KRW", "PHP", "THB", "VND", "AED"])
    expect(p.locator("#office option")).to_have_text(["SG", "MY", "ID"])
    assert p.get_attribute("#employee_name", "placeholder") == "Your full name"
    assert p.get_attribute("#employee_name", "autocomplete") == "name"
    expect(p.locator("#employee_name")).to_have_value("")
    expect(p.locator("#downloadBtn")).to_be_disabled()
    expect(p.locator("#downloadLabel")).to_have_text("Download claim")
