---
key: RCP-6
title: Finish the page in Artefact's style
line: feature
ui: true
depends_on: [RCP-3, RCP-4]
files_expected: [app/static/index.html]
---

## Request

The page works; now it gets its finished look: a 2026 working tool in Artefact's brand. Artefact's identity is a deep navy, white space, one coral dot, a classic serif for its voice and a halftone dot pattern. The page uses those four things and nothing else from the brand: a navy header band, white work surfaces on a cool grey ground, the rate slip as a navy card with a halftone corner and one coral dot beside the total, and a serif only for the form title and the slip heading. Everything else is a familiar, quiet product UI. This ticket describes the target in words and values. Behaviour, texts and element ids from earlier tickets stay as they are.

## Behaviour to reproduce

### Colour tokens (CSS custom properties on `:root`)

| Token | Value | Use |
|---|---|---|
| `--brand` | `#0E1737` | header band and slip background |
| `--ink` | `#0E1737` | body text, primary buttons, focus rings on light surfaces, selection, `accent-color` |
| `--ink-hover` | `#1B2550` | hover of the primary button |
| `--accent` | `#FF6436` | the dot beside the total, focus rings on navy surfaces, the status line's progress bar; nothing else |
| `--surface` | `#FFFFFF` | panels, table, drop zone, form fields |
| `--canvas` | `#F4F5F8` | page ground |
| `--subtle` | `#EEF0F5` | row hover, the open detail row, ghost button hover |
| `--line` | `#E2E5EC` | panel borders, dividers, table row rules |
| `--line-strong` | `#8B92A8` | control boundaries: field borders, the drop zone's dashed border, ghost button border |
| `--muted` | `#5A6178` | secondary text: labels, hints, metadata, placeholders, the status line |
| `--on-brand` | `#FFFFFF` | text on navy |
| `--on-brand-muted` | `#AEB4C8` | labels and secondary text on navy |
| `--danger` | `#B42318` | errors on light surfaces: error status text, field errors, invalid borders, blocking flags |
| `--danger-on-brand` | `#FCA5A5` | errors inside the slip: line and rate errors, the note when receipts are excluded |
| `--warning` | `#B54708` | decision flags: possible duplicates and other "needs a look" flags, the duplicate box border |
| `--success` | `#6CE9A6` | the health pill's dot on the band while Gemini is ready |

Three rules govern colour:
- Coral is a mark. It appears in three places only (the total's dot, focus on navy, the progress bar) and never as text, fill of a large area, hover or decoration.
- Red means an error. Amber means a decision the user still owes. Neither appears for anything else.
- Secondary text uses `--muted` on light surfaces and `--on-brand-muted` on navy.

The page is light only (`color-scheme: light`).

### Type

Fonts: Geist (400, 500, 600) for the interface and every figure, and EB Garamond (500) for the form title and the slip heading, loaded from Google Fonts, with the fallbacks `system-ui, -apple-system, "Segoe UI", sans-serif` and `Georgia, "Times New Roman", serif`. No monospace face.

| Role | Font | Size | Weight | Other |
|---|---|---|---|---|
| Form title (header band) | EB Garamond | 22px | 500 | |
| Slip heading | EB Garamond | 18px | 500 | letter-spacing 0.04em; sub-line Geist 400 12px in `--on-brand-muted` |
| Total figure | Geist | 40px | 600 | line-height 1, letter-spacing -0.02em, at every width |
| Compact total (table header) | Geist | 20px | 600 | |
| Panel heading | Geist | 18px | 600 | letter-spacing -0.01em |
| Title small (drop zone call, sign-off summary) | Geist | 15px | 600 | |
| Body | Geist | 15px | 400 | line-height 1.5; empty-state text capped at 62ch |
| Body small (buttons at 500, status line, drop zone hint, table cells, slip lines) | Geist | 14px | 400 | line-height 1.5 |
| Label (field labels, column headers, flag line, field errors, slip sub-lines) | Geist | 12px | 500 | header-band labels at 13px in `--on-brand-muted` |
| Amount (converted cell) | Geist | 14px | 600 | right-aligned |

Every amount, rate, date, count, currency code and project code is set with `font-variant-numeric: tabular-nums`, so columns of figures line up.

### Layout
- Page: a grid of two columns, `minmax(0, 1fr)` for the work area and `clamp(320px, 26vw, 380px)` for the slip, gap 28px, max width 1600px, centred, padding `28px 32px 56px`.
- Header band: background `--brand`, text `--on-brand`, two rows. Row one is 64px high with padding `10px 32px`: the form title, the claim details, and Download pushed to the right (gaps 14px and 28px). Row two is the "Same on every receipt" group. A hairline of white at 12% separates the rows.
- From 1280px the band is sticky. A script writes its height to `--bar-h`; the slip sticks at `top: calc(var(--bar-h) + 28px)`. The table's column header sticks at `top: var(--bar-h)` at every width. A band taller than 132px stops being sticky. Whenever the band is not sticky (below 1280px, or taller than 132px), `--bar-h` is `0px`, so the column header sticks to the top of the window.
- Work area, top to bottom: sign-off panel, drop zone, status line, reading queue, then the empty state or the receipt table panel.
- Table: fixed layout, 9 columns: No. 36px, photo 46px, date 128px, country 120px, category fluid, currency 60px, amount 92px, converted 88px, checked 120px.
- Detail row: background `--subtle`; a photo well of `minmax(280px, 42%)` on `--canvas`, at most 560px tall with its own scroll, beside the duplicate box, the description and the remarks; Close at the right.
- Spacing steps: 4, 8, 12, 16, 20, 24, 28, 32px.

Responsive rules:

| Width | Change |
|---|---|
| up to 1439px | header row one has a column gap of 20px; the claim details and the "Same on every receipt" group have a column gap of 16px; claim-detail inputs are 160px wide, "Same on every receipt" inputs 130px, and the Client and Project inputs 190px |
| up to 1279px | one column; header and slip are static; the slip sits below the work area, max width 560px; the slip's lines scroll inside it at a height of at most `min(46vh, 520px)`; the compact `TOTAL SGD` shows in the table header |
| up to 999px | the table scrolls sideways inside its panel at a minimum width of 860px |
| up to 860px | a detail row stacks, photo above, max width 420px; sign-off fields in two columns |
| up to 560px | page and header padding 16px; Download at full width; header fields stretch with labels at the left, each input at most 240px wide; field grids in one column; the drop zone wraps with its button under the text; the total figure stays 40px |

### Depth and shape
- Panels (sign-off, empty state, table) are `--surface` with a 1px `--line` border and `box-shadow: 0 1px 2px rgb(14 23 55 / .05)`.
- The slip is the only raised object: `box-shadow: 0 16px 40px -12px rgb(14 23 55 / .45)`.
- Fields, buttons, the header band and the drop zone carry no shadow.
- Radii: 8px buttons, fields, header fields and table cells; 12px panels and the drop zone; 16px the slip; 6px thumbnails and the photo well; 999px the progress bar and count chips.

### Components

Buttons: 40px high, padding `0 16px`, radius 8px, Geist 500 14px, 8px gap to an icon, 0.15s transitions on background, border and colour. Icons are drawn as 1.5px-stroke SVG at 16px (20px in the drop zone), in one style.

| Button | Rest | Hover | Disabled | Used for |
|---|---|---|---|---|
| Primary | `--ink` fill, white text | `--ink-hover` | opacity 0.45 | `Choose files`, `Accept N unflagged`, the row's Accept or Keep both (small: 32px high, padding `0 10px`, 13px), `Duplicate, remove this one` |
| On brand | white fill, `--ink` text, on the band | `--subtle` | white at 16% with `--on-brand-muted` text | Download |
| Ghost | `--surface` fill, 1px `--line-strong` border, `--ink` text | `--subtle` | | `Close`, `Not a duplicate, keep both` |

A busy button (`aria-busy="true"`) shows the progress cursor.

Focus: every control shows `outline: 2px solid` at a 2px offset, `--ink` on light surfaces and `--accent` on the header band and the slip.

Fields:
- Form field: a 12px `--muted` label above a 40px box: 1px `--line-strong` border, radius 8px, `--surface` fill, 15px value, padding `0 12px`.
- Focus: the border becomes `--ink` and the field carries the ink focus outline.
- Invalid: the border becomes `--danger`; a field message, where one exists, is 12px `--danger` under the box.
- Selects: native appearance removed, a 16px `--ink` chevron at the right. Date inputs use an `--ink` calendar icon.
- Header field: 36px high, radius 8px, 1px border of white at 40% on a fill of white at 8%, `--on-brand` text, a white chevron on selects, the label inline at the left in 13px `--on-brand-muted`. Inputs are 190px wide in the claim details and 170px in the "Same on every receipt" group; both groups space their fields with gaps of 10px between rows and 20px between columns.

Table:
- Column header: 12px 500 `--muted` on `--surface`, 40px high, a 1px `--line` bottom rule. Rows are split by `--line` hairlines; a hovered row takes `--subtle`.
- Group rows: 14px 600 `--ink` with a count chip (12px 600, `--subtle` fill, radius 999px, padding `2px 8px`) and a 13px `--muted` hint. The "Needs a look" chip uses `--warning` text. The "No issues found" group row has 24px more space above it.
- Cells: 34px high, padding `0 6px` inside a table cell padded `8px 4px`, so three currency letters fit the 60px column; transparent, radius 8px, a transparent 1px border that turns `--line-strong` on hover, `--ink` on focus with the focus outline, and `--danger` when invalid.
- Flag line: 12px under the category select, starting with a 6px dot of the flag's colour; `--danger` for blocking problems, `--warning` at 500 for decisions.
- Converted cell: a 1px dotted `--muted` underline while the rate loads, `--danger` `no rate` on error.
- Checked cell: a native checkbox of 18px with the ink accent, or the small Accept button, plus a 28px ghost remove button with a 16px icon.
- Thumbnails: buttons of 34 by 44px, radius 6px; an open one carries a 2px ink outline at a 2px offset.
- A row that just joined fades from 35% to full opacity over 0.6s.

Other containers:
- Drop zone: `--surface`, 1.5px dashed `--line-strong` border, radius 12px, min height 76px, padding `14px 22px`, a 20px upload icon in `--ink`, title and `--muted` hint, the primary button at the right. Hover or drag-over: the border turns `--ink` and the fill `--subtle`. Focus within: the ink focus outline.
- Empty state: a panel with padding `36px 40px`.
- Sign-off: a collapsed panel; its summary carries the `--muted` status and a 16px ink chevron that turns 180 degrees when open.
- Status line: 14px `--muted` on the canvas; `--danger` for an error; while work runs, a track of 120 by 3px in `--line` with an `--accent` bar of 40% width that sweeps across in 1.1s, repeating.
- Duplicate box: a 1px dashed `--warning` border, radius 8px, the two pictures side by side.
- Health pill (`#health`, in the header band): 26px high, radius 999px, padding `0 10px`, a fill of white at 8%, 12px 500 `--on-brand` text led by a 6px dot in `--success` while Gemini is ready and `--danger-on-brand` while the key is missing or Gemini fails.
- Queue items, the status line's Undo and "Open full size": the ghost button at 32px (Retry, Remove) and an underlined `--ink` link (Undo, "Open full size").

### The slip
- `--brand` background, `--on-brand` text, radius 16px, 320 to 380px wide, padding 24px.
- Halftone corner: a `::before` layer fills the top-right 180 by 180px with white dots (`radial-gradient(circle, rgb(255 255 255 / .24) 1.4px, transparent 1.8px)` on a 10px grid), faded by `mask-image: radial-gradient(circle at 100% 0, #000, transparent 70%)`. It sits behind the text and ignores the pointer.
- Heading at the left; 1px rules of white at 12% separate the heading, the lines and the rates block.
- Line: a grid of the number (22px wide, `--on-brand-muted`), a thumbnail of 30 by 38px with radius 6px and cover fit, the description with its `--on-brand-muted` sub-line, and the right-aligned value (14px 500) with the original amount under it in 12px.
- Line states: pending shows the value in `--on-brand-muted` with a 1px dotted underline; ok shows `--on-brand`; error shows a `--danger-on-brand` value and reason line.
- Rates block: a 12px 500 `--on-brand-muted` section header, then two columns per row: the term at the left, the IDR rate right-aligned with the small text in 12px `--on-brand-muted` under it. Pending rows are dotted. Error rows are `--danger-on-brand` with an underlined `Try again` in `--on-brand`.
- Close: a 1px rule of white at 24%, then the `TOTAL SGD` label (12px 600, letter-spacing 0.04em, `--on-brand-muted`) led by an 8px `--accent` dot, and the 40px figure in `--on-brand` under it.
- Reimbursed line: 13px label and 15px 500 figure in `--on-brand`, dotted while its rate loads.
- Note: 12px `--on-brand-muted`; `--danger-on-brand` when receipts are excluded.
- From 1280px the slip is capped at the viewport height under the header (`max-height: calc(100vh - var(--bar-h) - 56px)`). The lines and the rates block form one section that shrinks to a minimum of 96px and scrolls; the heading, the total, the reimbursed line and the note always show in full.

### Motion
- Easing token `--ease: cubic-bezier(.16, 1, .3, 1)`.
- Line feed, the page's one authored moment: a new slip line animates `clip-path` from `inset(0 0 100% 0)` to `inset(0)` with 10px of downward travel over 0.46s, then scrolls into view.
- State changes: 0.15s on colour, background, border and outline.
- `prefers-reduced-motion: reduce` removes the line feed, the row fade and the progress sweep; lines appear in place.

### Browser surfaces
- `::selection`: background `rgb(14 23 55 / .14)`, text `--ink`; inside the slip, background `rgb(255 255 255 / .24)`.
- `caret-color: var(--ink)`; `accent-color: var(--ink)`.
- Scrollbars: `scrollbar-width: thin`, thumb `--line-strong`, track transparent; inside the slip, thumb white at 30%.

### Accessibility floor
- Text contrast of 4.5:1 or more: `--muted` on `--surface` 6.2:1 and on `--canvas` 5.6:1; `--danger` on `--surface` 6.6:1; `--warning` 5.4:1; `--on-brand-muted` on `--brand` 8.5:1; `--danger-on-brand` on `--brand` 9.3:1.
- Control boundaries and focus at 3:1 or more: `--line-strong` on `--surface` 3.1:1; header field border (white at 40% on navy) 3.8:1; `--accent` focus on `--brand` 6.0:1.
- The health dot (`--success` on `--brand` 11.6:1) repeats what the pill's text says.
- `--accent` on white is 2.9:1, so coral never carries text or a control boundary on a light surface; the progress bar repeats what the status text already says.
- No logo and no wordmark: the band reads `--brand`, the single token to change for another brand.

### Earlier tests
This ticket may change earlier tests in two ways only:
- A test that pins an error colour moves to `--danger`, `rgb(180, 35, 24)`.
- The Google Fonts requests (`fonts.googleapis.com`, `fonts.gstatic.com`) are the page's only requests off the local server. Page tests may block them, and a check of blocked requests leaves those two hosts out.

## Acceptance criteria

1. `getComputedStyle(document.documentElement)` returns the 16 token values of the table above (for example `--brand` is `#0E1737`, `--accent` is `#FF6436` and `--danger` is `#B42318`); the body background computes to `rgb(244, 245, 248)` and the header band to `rgb(14, 23, 55)`.
2. At a viewport of 1440 by 900 with two receipts, the page has two columns; the slip is between 320 and 380px wide with background `rgb(14, 23, 55)`, a 16px radius and a `::before` whose `background-image` contains `radial-gradient`; the header band and the slip stay in view after the page scrolls by 600px; the total figure computes to `font-size: 40px`, weight 600, colour `rgb(255, 255, 255)` in a Geist stack; the dot before `TOTAL SGD` computes to background `rgb(255, 100, 54)`; the form title computes to an EB Garamond stack.
3. At a viewport of 1366 by 800 a claim-detail input in the header computes to 160px wide. At 1024 by 800 the slip sits below the table with a width of at most 560px, the header scrolls away with the page, the table's column header stays at the top of the window after the page scrolls by 600px, and the table header shows the compact `TOTAL SGD` figure. At 900 by 800 the table scrolls sideways inside its panel and the page itself has no sideways scroll. At 480 by 800 the Download button spans the header's content width.
4. A text search of the page's CSS finds `#FF6436` or `var(--accent)` only in rules for the total's dot, focus on the header band and the slip, and the progress bar, and `--danger` only in rules for errors and invalid states; an Amount cell with a blocking flag shows a `rgb(180, 35, 24)` border, a focused cell shows an `rgb(14, 23, 55)` border and outline, and a focused header field shows an `rgb(255, 100, 54)` outline.
5. With `prefers-reduced-motion: reduce` emulated, a new receipt's slip line and table row appear with no animation (`animation-name: none`), and every behaviour criterion of RCP-3 part A to RCP-4 part C still passes.

## Out of scope

- New behaviour, new texts and new endpoints.
- A dark theme, the Artefact logo or wordmark, and brand colours beyond the tokens above.
- Print styles and languages other than English.
