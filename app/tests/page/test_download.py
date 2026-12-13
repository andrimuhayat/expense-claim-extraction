"""Part C of RCP-4: Download sends the whole claim to POST /api/claims and saves the file it returns."""
import re

import pytest
from openpyxl import load_workbook
from playwright.sync_api import expect

from api import claims

MYR_55 = {"vendor": "Kedai Satu", "date": "2026-10-05", "amount": 55.0, "currency": "MYR", "category": "Meal",
          "country_of_booking": "Malaysia", "remarks": None}
IDR_44000 = {"vendor": "Warung Dua", "date": "2026-10-05", "amount": 44000, "currency": "IDR", "category": "Meal",
             "country_of_booking": "Indonesia", "remarks": None}
CLAIMS = re.compile(r"/api/claims$")
SHARED = ("client", "project", "project_code", "chargeable", "chargeable_other_entity")


@pytest.fixture(autouse=True)
def outputs(monkeypatch, tmp_path):
    folder = tmp_path / "outputs"
    monkeypatch.setattr(claims, "OUTPUTS_DIR", folder)
    return folder


def msg(page):
    return page.locator("#status .msg")


def add_checked_claim(page, model, add_samples):
    for reply in (MYR_55, IDR_44000):
        model.reply = dict(reply)
        add_samples(1)
    expect(page.locator("#acceptAllBtn")).to_have_text("Accept 2 unflagged")
    page.locator("#acceptAllBtn").click()
    expect(page.locator("#downloadLabel")).to_have_text("Download · 2 receipts")


def claim_requests(page):
    urls = []
    page.on("request", lambda request: urls.append(request.url) if "/api/claims" in request.url else None)
    return urls


def test_download_sends_the_whole_claim_and_saves_the_file_it_returns(claim_page, model, add_samples, hold, outputs):
    add_checked_claim(claim_page, model, add_samples)
    ids = claim_page.evaluate("() => receipts.map(r => r.receiptId)")
    claim_page.locator("#employee_name").fill("Alex Tan")
    button, held = claim_page.locator("#downloadBtn"), hold(CLAIMS)
    with claim_page.expect_request(CLAIMS) as sent, claim_page.expect_download() as saved:
        button.click()
        expect(button).to_have_attribute("aria-busy", "true")
        expect(button).to_be_disabled()
        expect(claim_page.locator("#downloadLabel")).to_have_text("Building claim…")
        expect(msg(claim_page)).to_have_text("Building the claim file for 2 receipts…")
        expect(claim_page.locator("#status progress")).to_have_count(1)
        held.release()
    # The server names the vendor as the remarks when the model gives none.
    item = {"receipt_date": "2026-10-05", "description": "Meals", "category": "Meal", "client": None, "project": None,
            "project_code": None, "chargeable": None, "chargeable_other_entity": None}
    assert sent.value.post_data_json == {
        "employee_name": "Alex Tan", "office": "ID", "claim_month": "2026-10", "target_currency": "SGD",
        "payout_currency": "IDR", "validated_by": "Val Checker", "business_director": None, "director": None,
        "items": [{**item, "receipt_id": ids[0], "country_of_booking": "Malaysia", "actual_currency": "MYR",
                   "amount_actual": 55, "remarks": "Kedai Satu"},
                  {**item, "receipt_id": ids[1], "country_of_booking": "Indonesia", "actual_currency": "IDR",
                   "amount_actual": 44000, "remarks": "Warung Dua"}]}
    assert saved.value.suggested_filename == "Alex-Tan-2026-10-2receipts.xlsx"
    assert (outputs / "Alex-Tan-2026-10-2receipts.xlsx").exists()
    expect(msg(claim_page)).to_have_text("Downloaded Alex-Tan-2026-10-2receipts.xlsx. The claim stays here if you "
                                         "need to change something and download again.")
    expect(button).not_to_have_attribute("aria-busy", "true")
    expect(claim_page.locator("#downloadLabel")).to_have_text("Download · 2 receipts")
    expect(claim_page.locator("tr.receipt")).to_have_count(2)


def test_the_downloaded_file_totals_equal_the_slip(claim_page, model, add_samples, tmp_path):
    add_checked_claim(claim_page, model, add_samples)
    claim_page.locator("#employee_name").fill("Alex Tan")
    with claim_page.expect_download() as saved:
        claim_page.locator("#downloadBtn").click()
    saved.value.save_as(tmp_path / "claim.xlsx")
    wb = load_workbook(tmp_path / "claim.xlsx")
    ex, gl = wb["Expenses"], wb["Expenses_for_Glints"]
    assert (ex["G66"].value, gl["H66"].value) == ("=SUM(G2:G65)", "=SUM(H12:H65)")
    for r in (12, 13):
        assert ex[f"G{r}"].value == f'=IF(E{r}="","",F{r}/INDEX($I$2:$I$9,MATCH(E{r},$H$2:$H$9,0)))'
        assert gl[f"G{r}"].value == f'=IF(E{r}="","",F{r}/INDEX(Expenses!$I$2:$I$9,MATCH(E{r},Expenses!$H$2:$H$9,0)))'
        assert gl[f"H{r}"].value == f'=IF(G{r}="","",G{r}*INDEX(Expenses!$I$2:$I$9,MATCH("IDR",Expenses!$H$2:$H$9,0)))'
    rate = {ex[f"H{r}"].value: ex[f"I{r}"].value for r in range(2, 10) if ex[f"H{r}"].value}
    head = [ex[f"G{r}"].value for r in range(2, 12)]
    assert not any(isinstance(v, str) and v.startswith("=") for v in head)
    g = [ex[f"F{r}"].value / rate[ex[f"E{r}"].value] for r in range(12, 66) if ex[f"E{r}"].value]
    g66 = sum(g) + sum(v for v in head if isinstance(v, (int, float)))
    h66 = sum(gl[f"F{r}"].value / rate[gl[f"E{r}"].value] * rate["IDR"] for r in range(12, 66) if gl[f"E{r}"].value)
    assert f"{g66:.2f}" == claim_page.locator("#total").text_content() == "20.40"
    assert f"{h66:,.2f}" == "290,865.30"
    assert (ex["D3"].value, ex["D4"].value) == ("IDR", "October")


def test_download_without_a_name_asks_for_it_and_sends_nothing(claim_page, model, add_samples):
    add_checked_claim(claim_page, model, add_samples)
    sent, name = claim_requests(claim_page), claim_page.locator("#employee_name")
    for typed in ("", "   "):
        name.fill(typed)
        claim_page.locator("#downloadBtn").click()
        expect(msg(claim_page)).to_have_text("Add your name in the header before downloading.")
        expect(claim_page.locator("#status")).to_have_class("error")
        expect(name).to_have_attribute("aria-invalid", "true")
        expect(name).to_be_focused()
    name.press_sequentially("Alex Tan")
    expect(name).not_to_have_attribute("aria-invalid", "true")
    assert sent == []


def test_the_claim_body_carries_the_header_fields_on_every_item(claim_page, model, add_samples):
    add_checked_claim(claim_page, model, add_samples)
    bodies = []

    def refuse(route):
        bodies.append(route.request.post_data_json)
        route.fulfill(status=500, json={"detail": "synthetic"})

    claim_page.route(CLAIMS, refuse)
    claim_page.locator("#employee_name").fill("  Alex Tan  ")
    claim_page.locator("#client").fill(" Client A ")
    claim_page.locator("#project").fill("Project A")
    claim_page.locator("#project_code").fill("PRJ-0001")
    claim_page.locator("#chargeable").select_option(index=2)
    claim_page.locator("#chargeable_other_entity").fill(" Entity Two ")
    claim_page.locator("#claimPanel summary").click()
    claim_page.locator("#validated_by").fill("  ")
    claim_page.locator("#business_director").fill(" Sam Lee ")
    claim_page.locator("#director").fill("")
    claim_page.get_by_role("button", name="Photo and remarks, No. 1, Kedai Satu", exact=True).click()
    claim_page.locator("tr.detail").first.get_by_label("Remarks", exact=True).fill("  ")
    with claim_page.expect_response(CLAIMS):
        claim_page.locator("#downloadBtn").click()
    header = {key: bodies[0][key] for key in ("employee_name", "validated_by", "business_director", "director")}
    assert header == {"employee_name": "Alex Tan", "validated_by": "", "business_director": "Sam Lee", "director": None}
    assert [{key: item[key] for key in SHARED} for item in bodies[0]["items"]] == [
        {"client": "Client A", "project": "Project A", "project_code": "PRJ-0001", "chargeable": "Yes to other entity",
         "chargeable_other_entity": "Entity Two"}] * 2
    assert [item["remarks"] for item in bodies[0]["items"]] == [None, "Warung Dua"]
    claim_page.locator("#chargeable").select_option("Yes to client")
    with claim_page.expect_response(CLAIMS):
        claim_page.locator("#downloadBtn").click()
    assert [item["chargeable_other_entity"] for item in bodies[1]["items"]] == [None, None]


@pytest.mark.parametrize("answer, reason", [
    (lambda route: route.fulfill(status=500, json={"detail": "Could not build the claim file: synthetic failure"}),
     "Could not build the claim file: synthetic failure"),
    (lambda route: route.fulfill(status=422, json={"detail": [{"msg": "synthetic"}]}), "Unprocessable Entity"),
    (lambda route: route.abort(), "The app did not answer."),
], ids=["500", "422-list", "no-answer"])
def test_a_failed_download_names_the_reason_and_keeps_the_claim(claim_page, model, add_samples, answer, reason):
    add_checked_claim(claim_page, model, add_samples)
    claim_page.route(CLAIMS, answer)
    claim_page.locator("#employee_name").fill("Alex Tan")
    button = claim_page.locator("#downloadBtn")
    button.click()
    expect(msg(claim_page)).to_have_text(f"Couldn't build the claim file: {reason}")
    expect(claim_page.locator("#status")).to_have_class("error")
    expect(button).not_to_have_attribute("aria-busy", "true")
    expect(button).to_be_enabled()
    expect(claim_page.locator("#downloadLabel")).to_have_text("Download · 2 receipts")
    expect(claim_page.locator("tr.receipt")).to_have_count(2)


def test_download_without_a_claim_month_asks_for_the_dates(claim_page, model, add_samples):
    add_checked_claim(claim_page, model, add_samples)
    sent = claim_requests(claim_page)
    claim_page.locator("#employee_name").fill("Alex Tan")
    claim_page.evaluate("() => { receipts.forEach(r => { r.date = ''; }); return downloadClaim(); }")
    expect(msg(claim_page)).to_have_text("Add the receipt dates first: the claim month comes from them.")
    expect(claim_page.locator("#status")).to_have_class("error")
    assert sent == []
