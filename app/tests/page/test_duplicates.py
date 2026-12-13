"""Part A of RCP-4: possible duplicates, the duplicate box and Keep both."""
from pathlib import Path

from playwright.sync_api import expect

SAMPLES = sorted((Path(__file__).resolve().parents[3] / "samples").glob("receipt-0*"))


def field(page, column, no):
    return page.get_by_label(f"{column}, No. {no}", exact=True)


def msg(page):
    return page.locator("#status .msg")


def titles(page):
    return page.locator("#rows tr.group .title")


def row(page, no):
    return page.locator("tr.receipt").filter(has=page.locator("td.no").get_by_text(f"{no:02d}", exact=True))


def detail(page, no):
    return row(page, no).locator("xpath=following-sibling::tr[1]")


def open_photo(page, no):
    page.get_by_role("button", name=f"Photo and remarks, No. {no}, Shop", exact=True).click()


def add_dated(model, add_samples, *days):
    for day in days:
        model.reply["date"] = f"2026-10-{day}"
        add_samples(1)


def test_the_same_file_twice_flags_the_second_row_as_the_same_photo(claim_page, model):
    rows = claim_page.locator("tr.receipt")
    for count in (1, 2):
        claim_page.set_input_files("#fileInput", SAMPLES[0])
        expect(rows).to_have_count(count)
    expect(row(claim_page, 2).locator("p.flags")).to_have_text("Same photo as No. 1")
    expect(row(claim_page, 1).locator("p.flags")).to_have_text("")
    expect(claim_page.get_by_label("Checked, No. 1, Shop", exact=True)).to_have_count(1)
    expect(claim_page.get_by_role("button", name="Keep both, No. 2", exact=True)).to_have_text("Keep both")
    open_photo(claim_page, 2)
    box = claim_page.get_by_role("region", name="Same photo as No. 1")
    expect(box).to_contain_text("This exact file is already on the claim. Remove it unless you meant to claim it twice.")
    expect(box).to_contain_text("No. 1 · Shop · 2026-10-05 · MYR 12.50")
    expect(box.locator("img")).to_have_attribute("alt", "Receipt photo: Shop")


def test_two_files_with_the_same_date_currency_and_amount_flag_the_second_as_a_near_match(claim_page, add_samples):
    add_samples(2)
    expect(row(claim_page, 2).locator("p.flags")).to_have_text("Same date and amount as No. 1")
    expect(claim_page.get_by_role("button", name="Keep both, No. 2", exact=True)).to_have_text("Keep both")
    open_photo(claim_page, 2)
    expect(claim_page.get_by_role("region", name="Looks like No. 1")).to_contain_text(
        "Same date, currency and amount as a receipt already on the claim. Compare the photos and decide.")
    field(claim_page, "Country of booking", 2).select_option("Not set")
    expect(row(claim_page, 2).locator("p.flags")).to_have_text("Country not set · Same date and amount as No. 1")
    expect(claim_page.get_by_role("button", name="Accept, No. 2", exact=True)).to_have_count(1)


def test_not_a_duplicate_keeps_both_and_moves_focus_to_the_description(claim_page, add_samples):
    add_samples(2)
    open_photo(claim_page, 2)
    claim_page.get_by_role("button", name="Not a duplicate, keep both", exact=True).click()
    expect(msg(claim_page)).to_have_text("Kept No. 2 as a separate receipt.")
    expect(row(claim_page, 2).locator("p.flags")).to_have_text("")
    expect(detail(claim_page, 2).get_by_label("Claim description", exact=True)).to_be_focused()
    expect(titles(claim_page)).to_have_text(["Needs a look · 1", "No issues found · 1"])
    expect(claim_page.get_by_role("button", name="Accept, No. 2", exact=True)).to_be_enabled()


def test_duplicate_remove_this_one_removes_the_later_row(claim_page, add_samples):
    add_samples(2)
    open_photo(claim_page, 2)
    claim_page.get_by_role("button", name="Duplicate, remove this one", exact=True).click()
    expect(claim_page.locator("tr.receipt td.no")).to_have_text(["01"])
    expect(msg(claim_page)).to_have_text("Removed No. 2, Shop.")
    expect(row(claim_page, 1).locator("p.flags")).to_have_text("")


def test_removing_the_earlier_receipt_clears_the_later_ones_flag(claim_page, add_samples):
    add_samples(2)
    claim_page.get_by_role("button", name="Remove No. 1, Shop", exact=True).click()
    expect(row(claim_page, 1).locator("p.flags")).to_have_text("")
    expect(titles(claim_page)).to_have_text(["Needs a look · 1"])
    expect(claim_page.get_by_role("button", name="Accept, No. 1", exact=True)).to_be_enabled()


def test_an_untouched_row_moves_up_when_an_edit_above_makes_it_a_duplicate(claim_page, model, add_samples):
    add_dated(model, add_samples, "05", "06")
    field(claim_page, "Date", 1).fill("2026-10-06")
    expect(claim_page.locator("tr.receipt td.no")).to_have_text(["02", "01"])


def test_ticking_a_checked_duplicate_clears_its_flag(claim_page, model, add_samples):
    add_dated(model, add_samples, "05", "06")
    claim_page.locator("#acceptAllBtn").click()
    field(claim_page, "Date", 1).fill("2026-10-06")
    box = claim_page.get_by_label("Checked, No. 2, Shop", exact=True)
    expect(box).not_to_be_checked()
    expect(claim_page.locator("#rows tr.group")).to_have_count(0)
    expect(claim_page.locator("#downloadLabel")).to_have_text("1 to check")
    box.check()
    expect(row(claim_page, 2).locator("p.flags")).to_have_text("")
    expect(claim_page.locator("#downloadLabel")).to_have_text("Download · 2 receipts")
