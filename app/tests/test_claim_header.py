"""RCP-3 part A: the claim header form and the Sign-off panel."""
from fastapi.testclient import TestClient
from playwright.sync_api import expect

import lists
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


def served_lists():
    return TestClient(main.app, base_url="http://127.0.0.1").get("/api/lists").json()


def test_chargeable_offers_not_set_then_served_values(claim_page):
    p = claim_page().page
    served = TestClient(main.app, base_url="http://127.0.0.1").get("/api/chargeable-options").json()
    expect(p.locator("#chargeable option")).to_have_text(["Not set", *served])
    assert p.locator("#chargeable option").first.get_attribute("value") == ""


def test_which_entity_shows_only_for_other_entity(claim_page):
    p = claim_page().page
    expect(p.locator("#chargeable option")).to_have_count(4)
    expect(p.locator("#otherWrap")).to_be_hidden()
    p.select_option("#chargeable", index=2)
    expect(p.locator("#otherWrap")).to_be_visible()
    assert p.get_attribute("#chargeable_other_entity", "placeholder") == "Entity name"
    p.select_option("#chargeable", "Yes to client")
    expect(p.locator("#otherWrap")).to_be_hidden()
    p.select_option("#chargeable", index=2)
    p.select_option("#chargeable", "No")
    expect(p.locator("#otherWrap")).to_be_hidden()


def test_client_and_project_suggest_served_names_and_accept_new_ones(claim_page):
    p = claim_page().page
    served = served_lists()
    client_list = p.get_attribute("#client", "list")
    project_list = p.get_attribute("#project", "list")
    expect(p.locator(f"#{client_list} option")).to_have_count(len(served["clients"]))
    assert p.eval_on_selector_all(f"#{client_list} option", "os => os.map(o => o.value)") == served["clients"]
    assert p.eval_on_selector_all(f"#{project_list} option", "os => os.map(o => o.value)") == served["projects"]
    p.fill("#client", "Client B")
    p.fill("#project", "Project B")
    expect(p.locator("#client")).to_have_value("Client B")
    expect(p.locator("#project")).to_have_value("Project B")
    for sel in ("#client", "#project", "#project_code", "#chargeable_other_entity"):
        assert p.get_attribute(sel, "autocomplete") == "off"
    assert p.get_attribute("#project_code", "spellcheck") == "false"
    assert p.get_attribute("#client", "placeholder") == "Client name"
    assert p.get_attribute("#project", "placeholder") == "Project name"
    assert p.get_attribute("#project_code", "placeholder") == "Project code"
    expect(p.locator("fieldset legend")).to_have_text("Same on every receipt")


def test_failed_list_load_shows_error_status(claim_page):
    p = claim_page(fail_lists={"/api/countries"}).page
    expect(p.locator("#status")).to_have_text("Couldn't load the template lists. Is the app server still running?")
    expect(p.locator("#status")).to_have_class("error")


def test_sign_off_status_follows_approvers(claim_page):
    p = claim_page().page
    expect(p.locator("#business_director")).to_have_value("")
    expect(p.locator("#director")).to_have_value("")
    expect(p.locator("#claimPanel summary")).to_contain_text("Sign-off")
    expect(p.locator("#claimSummary")).to_have_text("Business Director and Director not set")
    assert p.locator("#claimPanel").get_attribute("open") is None
    p.locator("#claimPanel summary").click()
    p.fill("#business_director", "Sam Lee")
    expect(p.locator("#claimSummary")).to_have_text("Director not set")
    p.fill("#director", "Jo Lim")
    expect(p.locator("#claimSummary")).to_have_text("approvers set")
    assert p.evaluate("signOffText('', 'Jo Lim')") == "Business Director not set"


def test_validated_by_fills_from_the_served_lists(claim_page, monkeypatch):
    real = lists.template_lists
    monkeypatch.setattr(lists, "template_lists", lambda: {**real(), "validated_by": "Val Checker"})
    p = claim_page().page
    expect(p.locator("#validated_by")).to_have_value("Val Checker")
