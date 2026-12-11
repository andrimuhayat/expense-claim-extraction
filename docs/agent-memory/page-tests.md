---
type: memory
topic: page-tests
updated: 2026-12-11
sources: [RCPAS-3, RCPAS-5]
---
# Page tests

- Assert a control's attributes on the live DOM through the `page` fixture, never by a regex on the source of `app/static/index.html`, which builds its controls in script. Learned in RCPAS-3.
- Compare a computed style with `as_computed(page, prop, <ticket literal>)` from `app/tests/page/test_visual_finish.py`, never a hand-written value, since Chrome at device pixel ratio 1 computes a 1.5px border as 1px. Learned in RCPAS-5.
