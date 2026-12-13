"""Part A of RCP-4: flags, the "Needs a look" group and its Accept button."""
from playwright.sync_api import expect


def field(page, column, no):
    return page.get_by_label(f"{column}, No. {no}", exact=True)


def msg(page):
    return page.locator("#status .msg")


def titles(page):
    return page.locator("#rows tr.group .title")


def row(page, no):
    return page.locator("tr.receipt").filter(has=page.locator("td.no").get_by_text(f"{no:02d}", exact=True))


def add_dated(model, add_samples, *days):
    for day in days:
        model.reply["date"] = f"2026-10-{day}"
        add_samples(1)


def test_a_receipt_read_without_date_currency_or_amount_waits_under_needs_a_look_until_accepted(claim_page, model, add_samples):
    model.reply = {"vendor": "Shop", "date": None, "amount": None, "currency": None, "category": "Coffee",
                   "country_of_booking": None, "remarks": None}
    add_samples(1)
    flags, accept = row(claim_page, 1).locator("p.flags"), claim_page.get_by_role("button", name="Accept, No. 1", exact=True)
    expect(titles(claim_page)).to_have_text(["Needs a look · 1"])
    expect(flags).to_have_text("Date missing · Currency missing · Amount missing · Country not set")
    for column in ("Date", "Currency", "Amount"):
        expect(field(claim_page, column, 1)).to_have_attribute("aria-invalid", "true")
        expect(field(claim_page, column, 1)).to_have_attribute("aria-describedby", flags.get_attribute("id"))
    expect(accept).to_be_disabled()
    field(claim_page, "Date", 1).fill("2026-10-05")
    field(claim_page, "Currency", 1).fill("MYR")
    field(claim_page, "Amount", 1).fill("12.50")
    field(claim_page, "Country of booking", 1).select_option("Malaysia")
    expect(flags).to_have_text("")
    expect(field(claim_page, "Amount", 1)).not_to_have_attribute("aria-invalid", "true")
    expect(titles(claim_page)).to_have_text(["Needs a look · 1"])
    expect(accept).to_be_enabled()
    accept.click()
    expect(claim_page.locator("#rows tr.group")).to_have_count(0)
    expect(claim_page.get_by_label("Checked, No. 1, Shop", exact=True)).to_be_checked()
    expect(msg(claim_page)).to_have_text("No. 1 accepted.")
    expect(claim_page.locator("#sheetTitle")).to_be_focused()


def test_an_inr_receipt_blocks_accept_and_download_until_it_is_removed(claim_page, model, add_samples):
    add_samples(1)
    model.reply.update(vendor="Chai Corner", amount=500.0, currency="INR", country_of_booking="India", remarks=None)
    add_samples(1)
    expect(row(claim_page, 2).locator("td.sgd")).to_have_text("no rate")
    expect(row(claim_page, 2).locator("p.flags")).to_have_text("No Bank Indonesia rate for INR")
    expect(titles(claim_page)).to_have_text(["Needs a look · 1", "No issues found · 1"])
    expect(claim_page.get_by_role("button", name="Accept, No. 2", exact=True)).to_be_disabled()
    expect(claim_page.locator("#acceptAllBtn")).to_have_text("Accept 1 unflagged")
    claim_page.locator("#acceptAllBtn").click()
    expect(claim_page.locator("#downloadBtn")).to_be_disabled()
    claim_page.get_by_role("button", name="Remove No. 2, Chai Corner", exact=True).click()
    expect(claim_page.locator("#downloadBtn")).to_be_enabled()
    expect(claim_page.locator("#downloadLabel")).to_have_text("Download · 1 receipt")


def test_a_receipt_without_a_country_can_be_accepted_with_its_flag_shown(claim_page, model, add_samples):
    add_samples(1)
    model.reply.update(date="2026-10-06", country_of_booking=None)
    add_samples(1)
    accept_all, box = claim_page.locator("#acceptAllBtn"), claim_page.get_by_label("Checked, No. 2, Shop", exact=True)
    expect(titles(claim_page)).to_have_text(["Needs a look · 1", "No issues found · 1"])
    expect(row(claim_page, 2).locator("p.flags")).to_have_text("Country not set")
    expect(accept_all).to_have_text("Accept 1 unflagged")
    accept = claim_page.get_by_role("button", name="Accept, No. 2", exact=True)
    expect(accept).to_be_enabled()
    accept.click()
    expect(claim_page.locator("#rows tr.group")).to_have_count(0)
    expect(row(claim_page, 2).locator("p.flags")).to_have_text("Country not set")
    expect(box).to_be_checked()
    expect(msg(claim_page)).to_have_text("No. 2 accepted.")
    expect(accept_all).to_be_focused()
    box.uncheck()
    claim_page.locator("#employee_name").focus()
    expect(claim_page.locator("#rows tr.group")).to_have_count(0)
    expect(accept_all).to_have_text("Accept 1 unflagged")


def test_an_empty_claim_description_blocks_the_row_and_marks_the_field(claim_page, add_samples):
    add_samples(1)
    claim_page.get_by_role("button", name="Photo and remarks, No. 1, Shop", exact=True).click()
    description = row(claim_page, 1).locator("xpath=following-sibling::tr[1]").get_by_label("Claim description", exact=True)
    description.fill(" ")
    expect(row(claim_page, 1).locator("p.flags")).to_have_text("Description missing: open the photo")
    expect(description).to_have_attribute("aria-invalid", "true")
    expect(claim_page.get_by_label("Checked, No. 1, Shop", exact=True)).to_be_disabled()


def test_a_row_moves_up_only_once_focus_leaves_it(claim_page, model, add_samples):
    add_dated(model, add_samples, "05", "06")
    field(claim_page, "Amount", 2).fill("")
    expect(claim_page.locator("tr.receipt td.no")).to_have_text(["01", "02"])
    expect(claim_page.locator("#rows tr.group")).to_have_count(0)
    claim_page.locator("#employee_name").focus()
    expect(claim_page.locator("tr.receipt td.no")).to_have_text(["02", "01"])
    expect(titles(claim_page)).to_have_text(["Needs a look · 1", "No issues found · 1"])


def test_a_click_that_takes_focus_from_a_row_about_to_move_lands_on_its_target(claim_page, model, add_samples):
    add_dated(model, add_samples, "05", "06")
    field(claim_page, "Amount", 2).fill("")
    box = claim_page.get_by_label("Checked, No. 1, Shop", exact=True)
    box.click(delay=50)   # the press outlasts a timer turn, as a person's does
    expect(box).to_be_checked()
    expect(claim_page.locator("tr.receipt td.no")).to_have_text(["02", "01"])


def test_accept_moves_focus_to_the_first_marked_field_of_the_next_row_under_needs_a_look(claim_page, model, add_samples):
    model.reply.update(country_of_booking=None)
    add_samples(1)
    model.reply.update(date=None, country_of_booking="Malaysia")
    add_samples(1)
    claim_page.get_by_role("button", name="Accept, No. 1", exact=True).click()
    expect(msg(claim_page)).to_have_text("No. 1 accepted.")
    expect(field(claim_page, "Date", 2)).to_be_focused()
