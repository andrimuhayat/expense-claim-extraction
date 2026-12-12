"""Part A of RCP-3: the claim header form."""
import re

import pytest
from playwright.sync_api import expect

CURRENCIES = ["SGD", "IDR", "MYR", "USD", "EUR", "GBP", "AUD", "JPY", "CNY", "HKD", "KRW", "PHP", "THB", "VND", "AED"]
LISTS_ERROR = "Couldn't load the template lists. Is the app server still running?"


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


def test_a_payout_chosen_before_the_lists_arrive_is_kept(page, hold):
    held = hold(re.compile(r"/api/lists$"))
    page.goto("/")
    page.locator("#payout_currency").select_option("USD")
    held.release()
    expect(page.locator("body")).to_have_attribute("data-lists", "ready")
    expect(page.locator("#payout_currency")).to_have_value("USD")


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


def test_chargeable_offers_not_set_then_the_three_served_values(claim_page):
    assert options(claim_page, "#chargeable") == [["Not set", ""], ["Yes to client", "Yes to client"],
                                                  ["Yes to other entity", "Yes to other entity"], ["No", "No"]]
    expect(claim_page.locator("#chargeable")).to_have_value("")


def test_which_entity_shows_only_for_the_other_entity_value(claim_page):
    chargeable, other = claim_page.locator("#chargeable"), claim_page.locator("#otherWrap")
    expect(other).to_be_hidden()
    chargeable.select_option(index=2)
    expect(other).to_be_visible()
    chargeable.select_option("Yes to client")
    expect(other).to_be_hidden()
    chargeable.select_option(index=2)
    expect(other).to_be_visible()
    chargeable.select_option("No")
    expect(other).to_be_hidden()


def test_client_and_project_suggest_the_served_names_and_accept_other_names(claim_page):
    for field, names in (("client", ["Client A", "Client C"]), ("project", ["Project A", "Project C"])):
        expect(claim_page.locator(f"#{field}")).to_have_attribute("list", f"{field}List")
        assert claim_page.eval_on_selector_all(f"#{field}List option", "os => os.map(o => o.value)") == names
    for field, typed in (("client", "Client B"), ("project", "Project B")):
        claim_page.locator(f"#{field}").fill(typed)
        expect(claim_page.locator(f"#{field}")).to_have_value(typed)
        assert claim_page.locator(f"#{field}").evaluate("el => el.checkValidity()") is True


def test_claim_fields_carry_their_placeholders_and_no_autocomplete(claim_page):
    expect(claim_page.locator("fieldset legend")).to_have_text("Same on every receipt")
    for field, placeholder in (("client", "Client name"), ("project", "Project name"),
                               ("project_code", "Project code"), ("chargeable_other_entity", "Entity name")):
        expect(claim_page.locator(f"#{field}")).to_have_attribute("placeholder", placeholder)
        expect(claim_page.locator(f"#{field}")).to_have_attribute("autocomplete", "off")
    expect(claim_page.locator("#project_code")).to_have_attribute("spellcheck", "false")


@pytest.mark.parametrize("name", ["categories", "chargeable-options", "countries", "lists"])
def test_a_failed_list_request_shows_the_lists_error(page, name):
    page.route(re.compile(rf"/api/{name}$"), lambda route: route.fulfill(status=500, body=""))
    page.goto("/")
    expect(page.locator("#status .msg")).to_have_text(LISTS_ERROR)
    expect(page.locator("#status")).to_have_class("error")
    expect(page.locator("body")).to_have_attribute("data-lists", "failed")


def test_sign_off_status_follows_both_approver_fields(claim_page):
    summary = claim_page.locator("#claimSummary")
    expect(summary).to_have_text("Business Director and Director not set")
    claim_page.locator("#claimPanel summary").click()
    claim_page.locator("#business_director").fill("Sam Lee")
    expect(summary).to_have_text("Director not set")
    claim_page.locator("#director").fill("Jo Lim")
    expect(summary).to_have_text("approvers set")
    claim_page.locator("#business_director").fill("")
    expect(summary).to_have_text("Business Director not set")
    claim_page.locator("#director").fill("  ")
    expect(summary).to_have_text("Business Director and Director not set")


def test_sign_off_panel_starts_closed_with_validated_by_from_the_lists(claim_page):
    assert claim_page.locator("#claimPanel").evaluate("el => el.open") is False
    expect(claim_page.locator("#claimPanel summary")).to_have_text(re.compile(r"^Sign-off"))
    expect(claim_page.locator("#validated_by")).to_have_value("Val Checker")
    expect(claim_page.get_by_label("Validated by", exact=True)).to_have_count(1)
    expect(claim_page.get_by_label("Business Director or Leader", exact=True)).to_have_value("")
    expect(claim_page.get_by_label("Director", exact=True)).to_have_value("")
