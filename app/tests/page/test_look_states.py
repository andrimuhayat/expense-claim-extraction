"""RCP-6, states and components: coral and red only where the ticket puts them, the focus rings and the component values."""
import re
from pathlib import Path

from playwright.sync_api import expect

ACCENT_RULES = {"#totalCur::before", "header :focus-visible", "#slip :focus-visible", "#status progress"}
ERROR_STATE = re.compile(r"\.error\b|\.bad\b|\[data-state=.?(error|failed).?\]|\[aria-invalid=.?true.?\]|\[data-kind=.?block.?\]")
DANGER, DANGER_ON_BRAND, WARNING, INK, CORAL = (
    "rgb(180, 35, 24)", "rgb(252, 165, 165)", "rgb(181, 71, 8)", "rgb(14, 23, 55)", "rgb(255, 100, 54)")
MYR_01 = {"vendor": "Kedai Satu", "date": "2026-10-01", "amount": 55.0, "currency": "MYR", "category": "Meal",
          "country_of_booking": "Malaysia", "remarks": None}
INR_02 = {**MYR_01, "vendor": "Chai Corner", "date": "2026-10-02", "amount": 500.0, "currency": "INR", "country_of_booking": "India"}
PNGS = sorted((Path(__file__).resolve().parents[3] / "samples").glob("receipt-0*.png"))


def css_rules(page):
    css = re.sub(r"/\*.*?\*/", "", page.eval_on_selector("style", "s => s.textContent"), flags=re.S)
    return css, [([" ".join(p.split()) for p in sel.split(",")], body) for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)]


def selectors_using(rules, pattern):
    return [parts for parts, body in rules if re.search(pattern, body, re.I)]


def pseudo(page, selector, prop, which="::before"):
    return page.evaluate("([s, p, w]) => getComputedStyle(document.querySelector(s), w).getPropertyValue(p)",
                         [selector, prop, which])


def has_css(locator, **props):
    for prop, value in props.items():
        expect(locator).to_have_css(prop.replace("_", "-"), value)


def test_coral_and_red_appear_only_in_their_rules(claim_page):
    expect(claim_page.locator("style")).to_have_count(1)
    css, rules = css_rules(claim_page)
    assert selectors_using(rules, r"#ff6436") == [[":root"]]
    assert not re.search(r"255,\s*100,\s*54|255\s+100\s+54", css)
    assert {part for parts in selectors_using(rules, r"var\(\s*--accent\s*\)") for part in parts} == ACCENT_RULES
    for token in (r"var\(\s*--danger\s*\)", r"var\(\s*--danger-on-brand\s*\)"):
        used = [part for parts in selectors_using(rules, token) for part in parts]
        assert used, token
        assert [part for part in used if not ERROR_STATE.search(part)] == [], token
    assert selectors_using(rules, r"#b42318|#fca5a5") == [[":root"]]
    assert not re.search(r"--(bad|fill|ok)\b", css)


def test_an_invalid_cell_a_focused_cell_and_a_focused_header_field_draw_the_ticket_colours(claim_page, model, add_samples):
    model.reply["amount"] = None
    add_samples(1)
    amount = claim_page.get_by_role("textbox", name="Amount, No. 1", exact=True)
    expect(amount).to_have_attribute("aria-invalid", "true")
    expect(amount).to_have_css("border-top-color", DANGER)
    expect(claim_page.locator("tr.receipt p.flags")).to_have_css("color", DANGER)
    currency = claim_page.get_by_role("textbox", name="Currency, No. 1", exact=True)
    currency.focus()
    has_css(currency, border_top_color=INK, outline_color=INK, outline_style="solid", outline_width="2px", outline_offset="2px")
    claim_page.locator("#employee_name").focus()
    has_css(claim_page.locator("#employee_name"), outline_color=CORAL, outline_style="solid", outline_width="2px", outline_offset="2px")


def test_errors_on_light_surfaces_use_danger(claim_page, model):
    model.error = "synthetic model outage"
    claim_page.set_input_files("#fileInput", PNGS[0])
    expect(claim_page.locator("#queue li")).to_have_attribute("data-state", "failed")
    expect(claim_page.locator("#queue li .state")).to_have_css("color", DANGER)
    expect(claim_page.locator("#status")).to_have_class("error")
    expect(claim_page.locator("#status")).to_have_css("color", DANGER)
    model.error, model.reply = None, dict(INR_02)
    claim_page.set_input_files("#fileInput", PNGS[1])
    sgd = claim_page.locator("tr.receipt td.sgd")
    expect(sgd).to_have_attribute("data-state", "error")
    expect(sgd).to_have_css("color", DANGER)


def test_slip_errors_use_danger_on_brand(claim_page, model, add_samples):
    for reply in (MYR_01, INR_02):
        model.reply = dict(reply)
        add_samples(1)
    line = claim_page.locator("#lines li").nth(1)
    expect(line).to_have_attribute("data-state", "error")
    for part in (line.locator(".value"), line.locator(".reason"), claim_page.locator('#rates > div[data-code="INR"] .main'),
                 claim_page.locator("#totalNote")):
        expect(part).to_have_css("color", DANGER_ON_BRAND)


def test_decision_flags_and_the_duplicate_box_use_warning(claim_page, add_samples):
    add_samples(2)
    second = claim_page.locator("tr.receipt").filter(has=claim_page.locator("td.no").get_by_text("02", exact=True))
    flags = second.locator("p.flags")
    expect(flags).to_have_text(re.compile("^Same date and amount as No. 1"))
    has_css(flags, color=WARNING, font_weight="500")
    flag_id = flags.get_attribute("id")
    assert pseudo(claim_page, f"#{flag_id}", "width") == "6px"
    second.locator("button.photo").click()
    box = claim_page.locator(".dup:visible")
    has_css(box, border_top_style="dashed", border_top_color=WARNING, border_top_left_radius="8px")
    expect(claim_page.locator("#rows .chip").first).to_have_css("color", WARNING)


def test_group_rows_show_a_count_chip_and_keep_their_title_text(claim_page, model, add_samples):
    claim_page.evaluate("() => { window.rowFlags = r => r === receipts[0] ? ['synthetic flag'] : []; }")
    for day in ("2026-10-01", "2026-10-02"):
        model.reply["date"] = day
        add_samples(1)
    expect(claim_page.locator("#rows tr.group .title")).to_have_text(["Needs a look · 1", "No issues found · 1"])
    chips = claim_page.locator("#rows tr.group .chip")
    expect(chips).to_have_text(["1", "1"])
    has_css(chips.nth(1), font_size="12px", font_weight="600", background_color="rgb(238, 240, 245)",
            border_top_left_radius="999px", padding="2px 8px")
    tops = claim_page.eval_on_selector_all("#rows tr.group th", "ths => ths.map((th) => parseFloat(getComputedStyle(th).paddingTop))")
    assert tops[1] == tops[0] + 24


def test_components_compute_the_ticket_values(claim_page, add_samples):
    claim_page.set_viewport_size({"width": 1440, "height": 900})
    add_samples(1)
    has_css(claim_page.locator("#acceptAllBtn"), height="40px", border_top_left_radius="8px", background_color=INK,
            color="rgb(255, 255, 255)", font_size="14px", font_weight="500", transition_duration=re.compile(r"^0\.15s"))
    has_css(claim_page.locator("#downloadBtn"), background_color="rgba(255, 255, 255, 0.16)", color="rgb(174, 180, 200)")
    has_css(claim_page.locator("#sheet thead th").first, font_size="12px", font_weight="500", color="rgb(90, 97, 120)",
            background_color="rgb(255, 255, 255)", height="40px")
    for panel in ("#sheet", "#claimPanel"):
        has_css(claim_page.locator(panel), border_top_left_radius="12px", border_top_color="rgb(226, 229, 236)",
                box_shadow="rgba(14, 23, 55, 0.05) 0px 1px 2px 0px")
    has_css(claim_page.get_by_role("textbox", name="Amount, No. 1", exact=True), height="34px", border_top_left_radius="8px",
            font_variant_numeric="tabular-nums")
    expect(claim_page.locator("#office")).to_have_css("appearance", "none")
    has_css(claim_page.locator("button.photo"), width="34px", height="44px", border_top_left_radius="6px")
    remove = claim_page.locator("tr.receipt button[title='Remove']")
    expect(remove.locator('svg[aria-hidden="true"]')).to_have_count(1)
    has_css(remove.locator("svg"), width="16px", height="16px")
    has_css(claim_page.locator("#drop"), border_top_style="dashed", border_top_color="rgb(139, 146, 168)",
            border_top_left_radius="12px", min_height="76px")
    expect(claim_page.locator('#drop svg[aria-hidden="true"]')).to_have_count(1)
    has_css(claim_page.locator("#drop svg"), width="20px", height="20px")
    has_css(claim_page.locator("#health"), height="26px", border_top_left_radius="999px")
    assert pseudo(claim_page, "#health", "background-color") == "rgb(108, 233, 166)"
    claim_page.eval_on_selector("#downloadBtn", "b => b.setAttribute('aria-busy', 'true')")
    expect(claim_page.locator("#downloadBtn")).to_have_css("cursor", "progress")
