"""RCP-6: the page's finished look, checked in headless Chrome through computed styles."""
import re

import pytest
from playwright.sync_api import expect

from live_app import SHOP_REPLY
from test_rate_slip import two_receipt_claim
from test_review_table import add, files

TOKENS = {
    "--brand": "#0E1737", "--ink": "#0E1737", "--ink-hover": "#1B2550", "--accent": "#FF6436",
    "--surface": "#FFFFFF", "--canvas": "#F4F5F8", "--subtle": "#EEF0F5", "--line": "#E2E5EC",
    "--line-strong": "#8B92A8", "--muted": "#5A6178", "--on-brand": "#FFFFFF",
    "--on-brand-muted": "#AEB4C8", "--danger": "#B42318", "--danger-on-brand": "#FCA5A5",
    "--warning": "#B54708", "--success": "#6CE9A6",
}


def style(page, selector, prop):
    return page.evaluate("([s, p]) => getComputedStyle(document.querySelector(s))[p]", [selector, prop])


@pytest.mark.parametrize("name,value", TOKENS.items())
def test_root_tokens_match_ticket(page, name, value):
    got = page.evaluate("n => getComputedStyle(document.documentElement).getPropertyValue(n).trim()", name)
    assert got == value


def test_body_and_band_colours(page):
    assert style(page, "body", "backgroundColor") == "rgb(244, 245, 248)"
    assert style(page, "header", "backgroundColor") == "rgb(14, 23, 55)"


def box(page, selector):
    return page.evaluate("s => { const r = document.querySelector(s).getBoundingClientRect();"
                         " return {left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width}; }",
                         selector)


def size(page, width, height):
    page.set_viewport_size({"width": width, "height": height})


def test_two_columns_and_sticky_at_1440(page, model):
    size(page, 1440, 900)
    two_receipt_claim(page, model)
    page.evaluate("() => { const m = document.querySelector('#sheet');"
                  " m.style.paddingBottom = Math.max(0, 2200 - document.documentElement.scrollHeight) + 'px'; }")
    page.evaluate("window.scrollTo(0, 600)")
    assert page.evaluate("window.scrollY") == 600
    assert box(page, "header")["top"] == 0
    slip, sheet = box(page, "#slip"), box(page, "#sheet")
    assert 0 <= slip["top"] < 900 and slip["bottom"] <= 900
    assert slip["left"] >= sheet["right"]


def test_form_title_is_garamond(page):
    assert "EB Garamond" in style(page, "h1", "fontFamily")
    assert style(page, "h1", "fontSize") == "22px"


def test_claim_input_160_at_1366(page):
    size(page, 1366, 800)
    assert box(page, "#employee_name")["width"] == 160


def test_download_full_width_at_480(page):
    size(page, 480, 800)
    header = page.evaluate("() => { const h = document.querySelector('header'); const c = getComputedStyle(h);"
                           " return h.clientWidth - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight); }")
    assert box(page, "#downloadBtn")["width"] == pytest.approx(header, abs=0.5)


def pseudo(page, selector, which, prop):
    return page.evaluate("([s, w, p]) => getComputedStyle(document.querySelector(s), w)[p]", [selector, which, prop])


def test_slip_card_at_1440(page, model):
    size(page, 1440, 900)
    two_receipt_claim(page, model)
    assert 320 <= box(page, "#slip")["width"] <= 380
    assert style(page, "#slip", "backgroundColor") == "rgb(14, 23, 55)"
    assert style(page, "#slip", "borderTopLeftRadius") == "16px"
    assert "radial-gradient" in pseudo(page, "#slip", "::before", "backgroundImage")
    assert style(page, "#total", "fontSize") == "40px"
    assert style(page, "#total", "fontWeight") == "600"
    assert style(page, "#total", "color") == "rgb(255, 255, 255)"
    assert "Geist" in style(page, "#total", "fontFamily")
    assert pseudo(page, "#totalCur", "::before", "backgroundColor") == "rgb(255, 100, 54)"
    assert "EB Garamond" in style(page, "#slipMonth", "fontFamily")
    expect(page.locator("#sheetTotal")).to_be_hidden()


def test_slip_below_table_at_1024(page, model):
    size(page, 1024, 800)
    two_receipt_claim(page, model)
    assert box(page, "#slip")["top"] >= box(page, "#sheet")["bottom"]
    assert box(page, "#slip")["width"] <= 560
    page.evaluate("() => { document.querySelector('#slip').style.marginBottom = '1200px'; }")
    page.evaluate("window.scrollTo(0, 300)")
    assert box(page, "header")["top"] < 0
    expect(page.locator("#sheetTotal")).to_be_visible()


def test_table_scrolls_inside_panel_at_900(page, model):
    size(page, 900, 800)
    two_receipt_claim(page, model)
    assert page.evaluate("() => { const s = document.querySelector('#sheet'); return s.scrollWidth > s.clientWidth; }")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_cell_states(page, model):
    model["reply"] = dict(SHOP_REPLY, amount=None)
    add(page, files(1, "a"), 1)
    amount = page.get_by_label("Amount, No. 1", exact=True)
    expect(amount).to_have_attribute("aria-invalid", "true")
    assert style(page, "tr.receipt input.amount", "borderTopColor") == "rgb(180, 35, 24)"
    currency = page.get_by_label("Currency, No. 1", exact=True)
    currency.focus()
    page.wait_for_function("() => getComputedStyle(document.activeElement).borderTopColor === 'rgb(14, 23, 55)'")
    focused = page.evaluate("() => { const c = getComputedStyle(document.activeElement);"
                            " return [c.borderTopColor, c.outlineColor, c.outlineStyle]; }")
    assert focused == ["rgb(14, 23, 55)", "rgb(14, 23, 55)", "solid"]
    page.focus("#employee_name")
    assert style(page, "#employee_name", "outlineColor") == "rgb(255, 100, 54)"


def css_rules(page):
    text = page.evaluate("document.querySelector('style').textContent")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return [(sel.strip(), body) for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text)
            if sel.strip() != ":root"]


def test_accent_and_danger_rules(page):
    rules = css_rules(page)
    accent = [sel for sel, body in rules if "--accent" in body or "#FF6436" in body.upper()]
    for sel in accent:
        dot = "#totalCur::before" in sel
        focus = ":focus-visible" in sel and (sel.startswith("header") or sel.startswith("#slip"))
        progress = "#status progress" in sel
        assert dot or focus or progress, f"coral outside its three places: {sel}"
    assert any("#totalCur::before" in sel for sel in accent), "the total's dot is missing"
    assert any(":focus-visible" in sel and sel.startswith("header") for sel in accent), "band focus is missing"
    assert any(":focus-visible" in sel and sel.startswith("#slip") for sel in accent), "slip focus is missing"
    assert any("#status progress" in sel for sel in accent), "the progress bar is missing"
    for sel, body in rules:
        if "var(--danger)" in body:
            assert re.search(r"error|invalid|block|failed", sel), f"red outside an error rule: {sel}"


WATCH = """() => {
  window.__anim = { lines: [], rows: [] };
  const note = (list, nodes, selector) => nodes.forEach((n) => {
    if (n.nodeType === 1 && n.matches(selector)) list.push(getComputedStyle(n).animationName);
  });
  new MutationObserver((records) => records.forEach((r) => note(window.__anim.lines, r.addedNodes, 'li')))
    .observe(document.getElementById('lines'), { childList: true });
  new MutationObserver((records) => records.forEach((r) => note(window.__anim.rows, r.addedNodes, 'tr.receipt')))
    .observe(document.getElementById('rows'), { childList: true });
}"""


def watch_two_receipts(page, model):
    page.evaluate(WATCH)
    two_receipt_claim(page, model)
    return page.evaluate("window.__anim")


def test_new_line_and_row_animate(page, model):
    seen = watch_two_receipts(page, model)
    assert seen["lines"].count("line-feed") == 2, seen
    assert "row-join" in seen["rows"], seen
    assert len(seen["lines"]) > 2, "a re-render rebuilds the lines; only the new ones may animate"


def test_reduced_motion_shows_no_animation(page, model):
    page.emulate_media(reduced_motion="reduce")
    seen = watch_two_receipts(page, model)
    assert seen["lines"] and set(seen["lines"]) == {"none"}, seen
    assert seen["rows"] and set(seen["rows"]) == {"none"}, seen
