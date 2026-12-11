"""RCP-3 part A: the claim header form, driven in headless Chrome."""
import re

from playwright.sync_api import expect



PAYOUT_CURRENCIES = ["SGD", "IDR", "MYR", "USD", "EUR", "GBP", "AUD", "JPY", "CNY", "HKD", "KRW", "PHP", "THB",
                     "VND", "AED"]


def option_values(page, selector):
    return page.eval_on_selector_all(f"{selector} option", "options => options.map(o => o.value)")


def option_texts(page, selector):
    return page.eval_on_selector_all(f"{selector} option", "options => options.map(o => o.textContent)")


def test_heading_and_header_fields_at_load(page):
    expect(page.locator("h1")).to_have_text("Expense Claim")
    employee = page.locator("#employee_name")
    expect(employee).to_have_value("")
    expect(employee).to_have_attribute("placeholder", "Your full name")
    expect(employee).to_have_attribute("autocomplete", "name")
    assert option_values(page, "#office") == ["SG", "MY", "ID"]
    expect(page.locator("#downloadBtn")).to_be_disabled()
    expect(page.locator("#downloadLabel")).to_have_text("Download claim")


def test_reimburse_in_follows_the_office(page):
    expect(page.locator("#office")).to_have_value("ID")
    expect(page.locator("#payout_currency")).to_have_value("IDR")
    page.select_option("#office", "MY")
    expect(page.locator("#payout_currency")).to_have_value("MYR")
    page.select_option("#office", "SG")
    expect(page.locator("#payout_currency")).to_have_value("SGD")
    page.select_option("#payout_currency", "USD")
    expect(page.locator("#payout_currency")).to_have_value("USD")
    page.select_option("#office", "ID")
    expect(page.locator("#payout_currency")).to_have_value("IDR")


def test_reimburse_in_offers_15_currencies_in_order(page):
    assert option_values(page, "#payout_currency") == PAYOUT_CURRENCIES


def test_chargeable_offers_not_set_then_the_served_values(page):
    expect(page.locator("#chargeable option")).to_have_count(4)
    assert option_texts(page, "#chargeable") == ["Not set", "Yes to client", "Yes to other entity", "No"]
    assert option_values(page, "#chargeable") == ["", "Yes to client", "Yes to other entity", "No"]


def test_which_entity_shows_only_for_the_other_entity_value(page):
    wrap = page.locator("#otherWrap")
    expect(wrap).to_be_hidden()
    page.select_option("#chargeable", index=2)
    expect(wrap).to_be_visible()
    expect(page.locator("#chargeable_other_entity")).to_have_attribute("placeholder", "Entity name")
    page.select_option("#chargeable", "Yes to client")
    expect(wrap).to_be_hidden()
    page.select_option("#chargeable", index=2)
    expect(wrap).to_be_visible()
    page.select_option("#chargeable", "No")
    expect(wrap).to_be_hidden()


def test_client_and_project_suggest_the_served_names(page):
    expect(page.locator("#client")).to_have_attribute("list", "clientList")
    expect(page.locator("#project")).to_have_attribute("list", "projectList")
    expect(page.locator("#clientList option")).to_have_count(2)
    assert option_values(page, "#clientList") == ["Client A", "Client C"]
    assert option_values(page, "#projectList") == ["Project A", "Project C"]


def test_client_and_project_accept_names_outside_the_suggestions(page):
    page.fill("#client", "Client B")
    page.fill("#project", "Project B")
    expect(page.locator("#client")).to_have_value("Client B")
    expect(page.locator("#project")).to_have_value("Project B")
    assert page.eval_on_selector("#client", "el => el.checkValidity()") is True
    assert page.eval_on_selector("#project", "el => el.checkValidity()") is True


def test_free_text_fields_turn_autocomplete_off(page):
    for field in ["#client", "#project", "#project_code", "#chargeable_other_entity"]:
        expect(page.locator(field)).to_have_attribute("autocomplete", "off")
    expect(page.locator("#project_code")).to_have_attribute("spellcheck", "false")
    expect(page.locator("#project_code")).to_have_attribute("placeholder", "Project code")


def test_same_on_every_receipt_group_is_labelled(page):
    expect(page.get_by_role("group", name="Same on every receipt")).to_be_visible()


def test_sign_off_status_follows_the_approvers(page):
    summary = page.locator("#claimSummary")
    expect(summary).to_have_text("Business Director and Director not set")
    page.locator("#claimPanel summary").click()
    page.fill("#director", "Jo Lim")
    expect(summary).to_have_text("Business Director not set")
    page.fill("#director", "")
    page.fill("#business_director", "Sam Lee")
    expect(summary).to_have_text("Director not set")
    page.fill("#director", "Jo Lim")
    expect(summary).to_have_text("approvers set")


def test_sign_off_panel_is_collapsed_and_validated_by_is_filled(page):
    expect(page.locator("#claimPanel")).not_to_have_attribute("open", "")
    expect(page.locator("#validated_by")).to_have_value("Val Tan")
    expect(page.locator("#business_director")).to_have_value("")
    expect(page.locator("#director")).to_have_value("")


def test_a_failed_list_request_shows_the_error(browser, live_url, template_lists):
    context = browser.new_context()
    try:
        tab = context.new_page()
        tab.route("**/api/countries", lambda route: route.fulfill(status=500, body="down"))
        tab.goto(live_url + "/")
        status = tab.locator("#status")
        expect(status).to_have_text("Couldn't load the template lists. Is the app server still running?")
        expect(status).to_have_class(re.compile(r"\berror\b"))
    finally:
        context.close()
