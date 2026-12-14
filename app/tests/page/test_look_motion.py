"""RCP-6, motion: a new slip line feeds in and a new row fades in, never under reduced motion, and never twice."""
import re
from pathlib import Path

import pytest
from playwright.sync_api import expect

EASE = "cubic-bezier(0.16, 1, 0.3, 1)"
PNGS = sorted((Path(__file__).resolve().parents[3] / "samples").glob("receipt-0*.png"))
AT_INSERT = """sel => { window.inserted ??= []; new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => {
  if (n.nodeType !== 1 || !(n.tagName === 'LI' || n.classList.contains('receipt'))) return;
  const s = getComputedStyle(n); window.inserted.push([n.tagName, s.animationName, s.animationDuration, s.animationTimingFunction]);
}))).observe(document.querySelector(sel), { childList: true }); }"""


def add_receipts(page, model, n):
    """n receipts, each with its own October date and its own bytes, so no flag regroups them."""
    rows = page.locator("tr.receipt")
    for i in range(n):
        model.reply["date"] = f"2026-10-{i + 1:02d}"
        page.set_input_files("#fileInput", {"name": f"look-{i + 1:02d}.png", "mimeType": "image/png",
                                            "buffer": PNGS[i % len(PNGS)].read_bytes() + bytes([i])})
        expect(rows).to_have_count(i + 1)


def observe(page, *selectors):
    for selector in selectors:
        page.evaluate(AT_INSERT, selector)


def inserted(page):
    return page.evaluate("window.inserted ?? []")


def progress_while_reading(page, hold):
    held = hold(re.compile(r"/api/extract"))
    page.set_input_files("#fileInput", PNGS[-1])
    progress = page.locator("#status progress")
    expect(progress).to_have_count(1)
    return held, progress


def test_with_reduced_motion_a_new_line_and_row_appear_without_animation(claim_page, model, hold):
    claim_page.emulate_media(reduced_motion="reduce")
    observe(claim_page, "#lines", "#rows")
    add_receipts(claim_page, model, 1)
    names = [entry[:2] for entry in inserted(claim_page)]
    assert sorted(names) == [["LI", "none"], ["TR", "none"]]
    expect(claim_page.locator("#lines li")).to_have_css("animation-name", "none")
    expect(claim_page.locator("tr.receipt")).to_have_css("animation-name", "none")
    held, progress = progress_while_reading(claim_page, hold)
    expect(progress).to_have_css("animation-name", "none")
    held.release()


def test_a_new_line_feeds_in_and_a_new_row_fades_in(claim_page, model, hold):
    observe(claim_page, "#lines", "#rows")
    add_receipts(claim_page, model, 1)
    assert sorted(inserted(claim_page)) == [["LI", "line-feed", "0.46s", EASE], ["TR", "row-join", "0.6s", EASE]]
    held, progress = progress_while_reading(claim_page, hold)
    expect(progress).to_have_css("animation-name", "progress-sweep")
    expect(progress).to_have_css("animation-duration", "1.1s")
    expect(progress).to_have_css("animation-iteration-count", "infinite")
    held.release()


def test_a_row_that_moves_to_needs_a_look_does_not_fade_again(claim_page, model):
    observe(claim_page, "#rows")
    add_receipts(claim_page, model, 2)
    assert [entry[1] for entry in inserted(claim_page)] == ["row-join", "row-join"]
    expect(claim_page.locator("tr.receipt.joined")).to_have_count(0)
    claim_page.evaluate("window.inserted = []")
    claim_page.get_by_role("textbox", name="Amount, No. 2", exact=True).fill("")
    claim_page.locator("#employee_name").focus()
    expect(claim_page.locator("tr.receipt td.no")).to_have_text(["02", "01"])
    moved = [entry for entry in inserted(claim_page) if entry[0] == "TR"]
    assert moved and all(name == "none" for _, name, *_ in moved)


@pytest.mark.parametrize("motion", ["reduce", "no-preference"])
def test_a_new_line_scrolls_into_view_inside_the_slip_and_the_window_stays_put(claim_page, model, motion):
    claim_page.emulate_media(reduced_motion=motion)
    claim_page.set_viewport_size({"width": 1440, "height": 700})
    add_receipts(claim_page, model, 6)
    claim_page.wait_for_function("""() => {
        const view = document.getElementById('slipScroll').getBoundingClientRect();
        const line = [...document.querySelectorAll('#lines li')].at(-1).getBoundingClientRect();
        return line.top >= view.top - 0.5 && line.bottom <= view.bottom + 0.5;
    }""")
    assert claim_page.locator("#slipScroll").evaluate("e => e.scrollTop") > 0
    assert claim_page.evaluate("scrollY") == 0
