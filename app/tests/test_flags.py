"""RCP-4 part A: flag receipts that need a look."""
from playwright.sync_api import expect

from page_harness import SHOP, browser, claim_page  # noqa: F401

EMPTY = {**SHOP, "date": None, "amount": None, "currency": None, "category": "Coffee", "country_of_booking": None}


def test_unread_fields_flag_the_row_and_mark_fields_invalid(claim_page):
    cp = claim_page(extract=EMPTY)
    p = cp.page
    cp.add_receipts(1)
    row = p.locator("tbody.needs tr.receipt")
    expect(p.locator("tbody.needs tr.group")).to_contain_text("Needs a look · 1")
    expect(row.locator("p.flags")).to_have_text("Date missing · Currency missing · Amount missing · Country not set")
    expect(row.locator("p.flags")).to_have_attribute("data-kind", "block")
    for sel in ("input[type=date]", "input.currency", "input.amount"):
        expect(row.locator(sel)).to_have_attribute("aria-invalid", "true")
        expect(row.locator(sel)).to_have_attribute("aria-describedby", row.locator("p.flags").get_attribute("id"))
    expect(row.locator("select.category")).not_to_have_attribute("aria-invalid", "true")


def test_flag_rules_table(claim_page):
    cp = claim_page()
    p = cp.page
    good = {"date": "2026-10-05", "category": "Meal", "currency": "MYR", "amount": 12.5, "description": "Meals",
            "country": "Malaysia", "sha256": "", "confirmed": False}
    cases = [({"category": ""}, ["Pick a category"]),
             ({"currency": "X1"}, ["Currency missing"]),
             ({"currency": " rm"}, []),
             ({"amount": -1}, ["Amount missing"]),
             ({"amount": 0}, ["Amount missing"]),
             ({"description": "  "}, ["Description missing: open the photo"]),
             ({"date": ""}, ["Date missing"]),
             ({"country": ""}, ["Country not set"])]
    for change, texts in cases:
        assert p.evaluate("r => rowFlags(r).map(f => f.text)", {**good, **change}) == texts, change
    assert p.evaluate("r => rowFlags(r)[0].kind", {**good, "country": ""}) == "look"
    assert p.evaluate("r => rowFlags(r)[0].kind", {**good, "amount": None}) == "block"


def test_empty_description_marks_the_detail_field_invalid(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(1)
    p.locator("#sheet tr.receipt button.photo").click()
    desc = p.get_by_label("Claim description")
    desc.fill(" ")
    expect(desc).to_have_attribute("aria-invalid", "true")
    expect(p.locator("#sheet tr.receipt p.flags")).to_have_text("Description missing: open the photo")
    desc.fill("Lunch")
    expect(desc).not_to_have_attribute("aria-invalid", "true")


def focused_label(p):
    return p.evaluate("document.activeElement.getAttribute('aria-label')")


def test_fixed_row_stays_until_accepted(claim_page):
    cp = claim_page(extract=EMPTY)
    p = cp.page
    cp.add_receipts(1)
    row = p.locator("#sheet tr.receipt")
    accept = p.get_by_role("button", name="Accept, No. 1")
    expect(accept).to_be_disabled()
    expect(row.locator("input.check")).to_be_hidden()
    row.locator("input[type=date]").fill("2026-10-05")
    row.locator("input.currency").fill("MYR")
    row.locator("input.amount").fill("12.50")
    row.locator("select.country").select_option("Malaysia")
    expect(row.locator("p.flags")).to_have_text("")
    expect(p.locator("tbody.needs tr.receipt")).to_have_count(1)
    expect(accept).to_be_enabled()
    accept.click()
    expect(p.locator("tbody.clean tr.receipt input.check")).to_be_checked()
    expect(p.locator("tbody.needs tr.receipt")).to_have_count(0)
    expect(p.locator("#status")).to_have_text("No. 1 accepted.")
    assert p.evaluate("document.activeElement === document.querySelector('#sheet h2')")


def test_country_flag_never_counts_as_unflagged(claim_page):
    cp = claim_page(extract=lambda i: (200, SHOP if i == 0 else {**SHOP, "amount": 20, "country_of_booking": None}))
    p = cp.page
    cp.add_receipts(2)
    expect(p.locator("#acceptAllBtn")).to_have_text("Accept 1 unflagged")
    p.click("#acceptAllBtn")
    needs = p.locator("tbody.needs tr.receipt")
    expect(needs.locator("td.no")).to_have_text(["02"])
    expect(needs.locator("p.flags")).to_have_text("Country not set")
    assert p.evaluate("claim.rows[1].checked") is False
    p.get_by_role("button", name="Accept, No. 2").click()
    clean = p.locator("tbody.clean tr.receipt")
    expect(clean.locator("td.no")).to_have_text(["01", "02"])
    expect(clean.nth(1).locator("input.check")).to_be_checked()
    expect(clean.nth(1).locator("p.flags")).to_have_text("Country not set")
    expect(p.locator("#downloadBtn")).to_be_enabled()


def test_accept_moves_focus_to_next_row_needing_a_look(claim_page):
    second = {**SHOP, "amount": 20, "date": None, "country_of_booking": None}
    cp = claim_page(extract=lambda i: (200, {**SHOP, "country_of_booking": None} if i == 0 else second))
    p = cp.page
    cp.add_receipts(2)
    p.get_by_role("button", name="Accept, No. 1").click()
    assert focused_label(p) == "Date, No. 2"


def test_accept_button_reads_its_text_and_number(claim_page):
    cp = claim_page(extract={**SHOP, "country_of_booking": None})
    p = cp.page
    cp.add_receipts(1)
    accept = p.locator("tbody.needs tr.receipt").get_by_role("button", name="Accept, No. 1")
    expect(accept).to_have_text("Accept")


def test_row_moves_only_after_focus_leaves(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(1)
    p.locator("#sheet input.amount").fill("")
    expect(p.locator("#sheet tr.receipt p.flags")).to_have_text("Amount missing")
    expect(p.locator("tbody.clean tr.receipt")).to_have_count(1)
    p.locator("#employee_name").focus()
    expect(p.locator("tbody.needs tr.receipt")).to_have_count(1)


INR_DETAIL = "Bank Indonesia Kurs Transaksi does not quote 'INR'; enter its rate manually."


def test_inr_receipt_blocks_until_removed(claim_page):
    cp = claim_page(extract=lambda i: (200, SHOP if i == 0 else
                                       {**SHOP, "vendor": "Taxi Co", "currency": "INR", "amount": 500}))
    p = cp.page
    cp.add_receipts(2)
    needs = p.locator("tbody.needs tr.receipt")
    expect(needs.locator("td.sgd")).to_have_text("no rate")
    expect(needs.locator("p.flags")).to_have_text("No Bank Indonesia rate for INR")
    expect(needs.locator("input.currency")).to_have_attribute("aria-invalid", "true")
    expect(p.get_by_role("button", name="Accept, No. 2")).to_be_disabled()
    expect(p.locator("#downloadBtn")).to_be_disabled()
    entry = p.evaluate("claim.rates.get('INR:2026-10')")
    assert (entry["httpStatus"], entry["detail"]) == (422, INR_DETAIL)
    p.click("#acceptAllBtn")
    p.get_by_role("button", name="Remove No. 2, Taxi Co").click()
    expect(p.locator("#downloadBtn")).to_be_enabled()
    expect(p.locator("#downloadLabel")).to_have_text("Download · 1 receipt")


def test_failed_sgd_rate_names_sgd(claim_page):
    cp = claim_page(rates={("MYR", 2026, 10): 4488.46})
    p = cp.page
    cp.add_receipts(1)
    expect(p.locator("#sheet tr.receipt p.flags")).to_have_text("No Bank Indonesia rate for SGD")
    entry = p.evaluate("claim.rates.get('SGD:2026-10')")
    assert (entry["httpStatus"], entry["detail"]) == (502, "no rate")
