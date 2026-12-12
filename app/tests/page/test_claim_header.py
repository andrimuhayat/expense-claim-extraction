"""Part A of RCP-3: the claim header form."""
import re

from playwright.sync_api import expect

CURRENCIES = ["SGD", "IDR", "MYR", "USD", "EUR", "GBP", "AUD", "JPY", "CNY", "HKD", "KRW", "PHP", "THB", "VND", "AED"]


def options(page, selector):
    return page.eval_on_selector_all(f"{selector} option", "os => os.map(o => [o.textContent, o.value])")


def test_office_starts_at_id_and_reimburse_in_follows_each_office_change(claim_page):
    office, payout = claim_page.locator("#office"), claim_page.locator("#payout_currency")
    expect(office).to_have_value("ID")
    expect(payout).to_have_value("IDR")
    office.select_option("MY")
    expect(payout).to_have_value("MYR")
    office.select_option("SG")
    expect(payout).to_have_value("SGD")
    payout.select_option("USD")
    office.select_option("ID")
    expect(payout).to_have_value("IDR")


def test_reimburse_in_offers_the_15_currencies_in_order(claim_page):
    assert options(claim_page, "#payout_currency") == [[c, c] for c in CURRENCIES]
    assert options(claim_page, "#office") == [["SG", "SG"], ["MY", "MY"], ["ID", "ID"]]


def test_the_built_in_office_map_applies_before_the_lists_arrive(page, hold):
    held = hold(re.compile(r"/api/lists$"))
    page.goto("/")
    expect(page.locator("body")).to_have_attribute("data-lists", "loading")
    expect(page.locator("#payout_currency")).to_have_value("IDR")
    page.locator("#office").select_option("MY")
    expect(page.locator("#payout_currency")).to_have_value("MYR")
    held.release()
    expect(page.locator("body")).to_have_attribute("data-lists", "ready")
    expect(page.locator("#payout_currency")).to_have_value("MYR")


def test_header_first_row_carries_the_ticket_attributes(claim_page):
    expect(claim_page.locator("h1")).to_have_text("Expense Claim")
    employee = claim_page.locator("#employee_name")
    expect(employee).to_have_value("")
    expect(employee).to_have_attribute("placeholder", "Your full name")
    expect(employee).to_have_attribute("autocomplete", "name")
    expect(claim_page.get_by_label("Employee", exact=True)).to_have_count(1)
    expect(claim_page.locator("#downloadBtn")).to_be_disabled()
    expect(claim_page.locator("#downloadLabel")).to_have_text("Download claim")
    expect(claim_page.locator("#health")).to_be_attached()


def test_header_values_are_not_kept_after_a_reload(claim_page):
    claim_page.locator("#employee_name").fill("Test Person")
    claim_page.locator("#office").select_option("MY")
    claim_page.locator("#payout_currency").select_option("USD")
    claim_page.reload()
    expect(claim_page.locator("body")).to_have_attribute("data-lists", "ready")
    expect(claim_page.locator("#employee_name")).to_have_value("")
    expect(claim_page.locator("#office")).to_have_value("ID")
    expect(claim_page.locator("#payout_currency")).to_have_value("IDR")
