"""RCP-6, the slip: a navy card with a halftone corner, a coral dot before the total and a scrolling middle."""
import re
from pathlib import Path

from playwright.sync_api import expect

GEIST = 'Geist, system-ui, -apple-system, "Segoe UI", sans-serif'
GARAMOND = '"EB Garamond", Georgia, "Times New Roman", serif'
PNGS = sorted((Path(__file__).resolve().parents[3] / "samples").glob("receipt-0*.png"))
WIDE = {"width": 1440, "height": 900}


def add_receipts(page, model, n):
    """n receipts, each with its own October date and its own bytes, so no flag regroups them."""
    rows = page.locator("tr.receipt")
    for i in range(n):
        model.reply["date"] = f"2026-10-{i + 1:02d}"
        page.set_input_files("#fileInput", {"name": f"look-{i + 1:02d}.png", "mimeType": "image/png",
                                            "buffer": PNGS[i % len(PNGS)].read_bytes() + bytes([i])})
        expect(rows).to_have_count(i + 1)


def pseudo(page, selector, prop, which="::before"):
    return page.evaluate("([s, p, w]) => getComputedStyle(document.querySelector(s), w).getPropertyValue(p)",
                         [selector, prop, which])


def rect(page, selector):
    return page.evaluate("s => document.querySelector(s).getBoundingClientRect().toJSON()", selector)


def test_the_slip_is_a_navy_card_with_a_halftone_corner(claim_page):
    claim_page.set_viewport_size(WIDE)
    slip = claim_page.locator("#slip")
    expect(slip).to_have_css("background-color", "rgb(14, 23, 55)")
    expect(slip).to_have_css("color", "rgb(255, 255, 255)")
    expect(slip).to_have_css("border-top-left-radius", "16px")
    expect(slip).to_have_css("padding-top", "24px")
    expect(slip).to_have_css("box-shadow", "rgba(14, 23, 55, 0.45) 0px 16px 40px -12px")
    assert "radial-gradient" in pseudo(claim_page, "#slip", "background-image")
    assert pseudo(claim_page, "#slip", "width") == pseudo(claim_page, "#slip", "height") == "180px"
    assert pseudo(claim_page, "#slip", "pointer-events") == "none"
    assert "radial-gradient" in pseudo(claim_page, "#slip", "mask-image")


def test_the_total_is_a_40px_geist_figure_led_by_a_coral_dot(claim_page, model):
    claim_page.set_viewport_size(WIDE)
    add_receipts(claim_page, model, 2)
    total = claim_page.locator("#total")
    for prop, value in [("font-size", "40px"), ("font-weight", "600"), ("color", "rgb(255, 255, 255)"), ("font-family", GEIST),
                        ("line-height", "40px"), ("letter-spacing", "-0.8px"), ("font-variant-numeric", "tabular-nums")]:
        expect(total).to_have_css(prop, value)
    assert pseudo(claim_page, "#totalCur", "background-color") == "rgb(255, 100, 54)"
    assert pseudo(claim_page, "#totalCur", "width") == "8px"
    for prop, value in [("font-size", "12px"), ("font-weight", "600"), ("color", "rgb(174, 180, 200)")]:
        expect(claim_page.locator("#totalCur")).to_have_css(prop, value)
    for prop, value in [("font-family", GARAMOND), ("font-size", "18px"), ("font-weight", "500"), ("letter-spacing", "0.72px")]:
        expect(claim_page.locator("#slipMonth")).to_have_css(prop, value)
    expect(claim_page.locator("#slipWho")).to_have_css("font-size", "12px")
    expect(claim_page.locator("#slipWho")).to_have_css("color", "rgb(174, 180, 200)")


def test_only_the_lines_and_rates_scroll_inside_a_full_slip(claim_page, model):
    claim_page.set_viewport_size({"width": 1440, "height": 700})
    add_receipts(claim_page, model, 6)
    scroller = claim_page.locator("#slipScroll")
    expect(scroller).to_have_css("overflow-y", "auto")
    scroll_height, client_height = scroller.evaluate("e => [e.scrollHeight, e.clientHeight]")
    assert scroll_height > client_height >= 96
    assert rect(claim_page, "#slip")["bottom"] <= 672
    for selector in ("#slipMonth", "#total", "#totalNote"):
        box = rect(claim_page, selector)
        assert box["top"] >= 0 and box["bottom"] <= 700, selector


def test_a_pending_line_and_the_reimbursed_line_are_dotted_while_the_rate_loads(claim_page, add_samples, hold):
    held = hold(re.compile(r"/api/rates\?"))
    add_samples(1)
    pay, value = claim_page.locator("#payTotal"), claim_page.locator("#payValue")
    expect(pay).to_have_attribute("data-state", "pending")
    expect(value).to_have_css("text-decoration-line", "underline")
    expect(value).to_have_css("text-decoration-style", "dotted")
    line_value = claim_page.locator("#lines li .value").first
    expect(line_value).to_have_css("text-decoration-style", "dotted")
    expect(line_value).to_have_css("color", "rgb(174, 180, 200)")
    held.release()
    expect(pay).to_have_attribute("data-state", "ok")
    expect(value).to_have_css("text-decoration-line", "none")
