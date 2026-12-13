"""RCP-4's fixed page rules, each run over a case table in one page.evaluate."""

READ = {"date": "2026-10-05", "category": "Meal", "currency": "MYR", "amount": 12.5, "description": "Meals",
        "country": "Malaysia", "sha256": "1" * 64, "confirmed": False}
OK = {"state": "ok", "code": ""}


def test_flag_rules_1_to_7_give_their_texts_in_the_ticket_order(page):
    cases = [({}, OK, []), ({"date": ""}, OK, ["Date missing"]), ({"date": "2026-1"}, OK, ["Date missing"]),
             ({"category": ""}, OK, ["Pick a category"]), ({"currency": "MY"}, OK, ["Currency missing"]),
             ({"currency": ""}, OK, ["Currency missing"]), ({"currency": " rm "}, OK, []),
             ({"amount": None}, OK, ["Amount missing"]), ({"amount": 0}, OK, ["Amount missing"]),
             ({"amount": -5}, OK, ["Amount missing"]), ({"description": "  "}, OK, ["Description missing: open the photo"]),
             ({}, {"state": "error", "code": "INR"}, ["No Bank Indonesia rate for INR"]),
             ({}, {"state": "pending", "code": ""}, []), ({"country": ""}, OK, ["Country not set"])]
    page.goto("/")
    got = page.evaluate("cs => cs.map(([r, c]) => receiptFlags(r, [], c).map(f => f.text))",
                        [[{**READ, **over}, c] for over, c, _ in cases])
    assert got == [e for _, _, e in cases]


def test_flags_1_to_6_block_and_mark_a_field_and_country_only_asks_for_a_look(page):
    bare = {**READ, "date": "", "category": "", "currency": "", "amount": None, "description": "", "country": ""}
    page.goto("/")
    got = page.evaluate("([r, c]) => receiptFlags(r, [], c).map(f => [f.text, f.kind, f.field, f.rate])",
                        [bare, {"state": "error", "code": "SGD"}])
    assert got == [["Date missing", "block", "date", False], ["Pick a category", "block", "category", False],
                   ["Currency missing", "block", "currency", False], ["Amount missing", "block", "amount", False],
                   ["Description missing: open the photo", "block", "description", False],
                   ["No Bank Indonesia rate for SGD", "block", "currency", True], ["Country not set", "look", None, False]]


FIRST, SECOND = READ, {**READ, "sha256": "2" * 64}


def test_a_row_is_compared_only_with_the_rows_above_it(page):
    cases = [({**READ, "date": "2026-10-09"}, [FIRST], ["Same photo as No. 1"]),
             (SECOND, [FIRST], ["Same date and amount as No. 1"]),
             ({**SECOND, "currency": "RM"}, [FIRST], ["Same date and amount as No. 1"]),
             ({**SECOND, "amount": 12.504}, [FIRST], ["Same date and amount as No. 1"]),
             ({**SECOND, "amount": 12.51}, [FIRST], []), ({**SECOND, "date": "2026-10-06"}, [FIRST], []),
             ({**SECOND, "amount": None}, [{**FIRST, "amount": None}], ["Amount missing"]),
             ({**SECOND, "date": ""}, [{**FIRST, "date": ""}], ["Date missing"]),
             ({**SECOND, "confirmed": True}, [FIRST], []),
             (READ, [FIRST, FIRST], ["Same photo as No. 1"]),
             (SECOND, [{**FIRST, "date": "2026-10-06"}, {**FIRST, "sha256": "3" * 64}], ["Same date and amount as No. 2"]),
             (FIRST, [], [])]
    page.goto("/")
    assert page.evaluate("cs => cs.map(([r, above]) => receiptFlags(r, above, {state: 'ok', code: ''}).map(f => f.text))",
                         [[r, a] for r, a, _ in cases]) == [e for _, _, e in cases]
    assert page.evaluate("([r, above]) => receiptFlags(r, above, {state: 'ok', code: ''})[0]", [SECOND, [FIRST]]) == {
        "kind": "look", "field": None, "text": "Same date and amount as No. 1", "rate": False,
        "dup": {"type": "near", "no": 1}}


def test_an_amount_prints_with_its_code_and_thousands_separators(page):
    cases = [(["MYR", 55], "MYR 55.00"), (["IDR", 44000], "IDR 44,000"), (["MYR", 1250], "MYR 1,250.00"),
             (["JPY", 1500.4], "JPY 1,500"), (["", 12.5], "??? 12.50"), (["MY", 12.5], "??? 12.50"),
             (["MYR", None], "MYR –"), (["", None], "??? –")]
    page.goto("/")
    assert page.evaluate("cs => cs.map(([c, a]) => amountText(c, a))", [c for c, _ in cases]) == [e for _, e in cases]


SGD_OK = {"state": "ok", "rate": 14257.56, "days": 22}
MYR_OK = {"state": "ok", "rate": 4488.46, "days": 22}
LOADING = {"state": "pending"}


def test_the_slip_heading_names_the_month_the_employee_and_the_office(page):
    page.goto("/")
    assert page.evaluate("[slipTitle(''), slipTitle('2026-10')]") == ["CLAIM", "CLAIM · OCT 2026"]
    assert page.evaluate("cs => cs.map(([n, o]) => slipWhoText(n, o))", [["Alex Tan", "SG"], ["", "ID"], ["  ", "MY"]]) == [
        "ALEX TAN · SG OFFICE", "EMPLOYEE · ID OFFICE", "EMPLOYEE · MY OFFICE"]


def test_a_slip_line_dates_and_categories_its_receipt(page):
    cases = [(["2026-10-05", "Meal"], "05.10 · Meal"), (["", "Meal"], "no date · Meal"),
             (["2026-10-05", ""], "05.10 · no category"), (["", ""], "no date · no category")]
    page.goto("/")
    assert page.evaluate("cs => cs.map(([d, c]) => slipWhen(d, c))", [c for c, _ in cases]) == [e for _, e in cases]


def test_rate_rows_cover_sgd_every_receipt_currency_and_the_payout(page):
    cases = [([["MYR", "IDR"], "IDR", "2026-10"], ["SGD", "IDR", "MYR"]),
             ([["MYR", "IDR"], "SGD", "2026-10"], ["SGD", "IDR", "MYR"]),
             ([["SGD"], "SGD", "2026-10"], []), ([["SGD"], "IDR", "2026-10"], ["SGD", "IDR"]),
             ([["INR", "MYR", "IDR"], "IDR", "2026-10"], ["SGD", "IDR", "INR", "MYR"]),
             ([["MYR"], "USD", "2026-10"], ["SGD", "MYR", "USD"]), ([["MYR"], "IDR", ""], []),
             ([["", "MY"], "IDR", "2026-10"], [])]
    page.goto("/")
    assert page.evaluate("cs => cs.map(([c, p, m]) => rateCodes(c, p, m))", [c for c, _ in cases]) == [e for _, e in cases]


def test_rate_rows_show_the_rate_the_days_and_the_cross_rate(page):
    def row(term, main, small):
        return {"term": term, "main": main, "small": small, "retry": False}

    cases = [(["SGD", SGD_OK, SGD_OK], row("SGD Oct 2026", "14,257.56 IDR", "per 1 SGD · max of 22 days")),
             (["IDR", None, SGD_OK], row("IDR Oct 2026", "base currency", "10,000 IDR = 0.7014 SGD")),
             (["IDR", None, LOADING], row("IDR Oct 2026", "base currency", " ")),
             (["MYR", MYR_OK, SGD_OK], row("MYR Oct 2026", "4,488.46 IDR", "max of 22 days · 1 MYR = 0.3148 SGD")),
             (["MYR", MYR_OK, LOADING], row("MYR Oct 2026", "4,488.46 IDR", "max of 22 days")),
             (["MYR", LOADING, SGD_OK], row("MYR Oct 2026", "reading Bank Indonesia…", "first lookup of a month: about 10 s"))]
    page.goto("/")
    assert page.evaluate("cs => cs.map(([c, e, s]) => rateRowText(c, '2026-10', e, s))",
                         [c for c, _ in cases]) == [e for _, e in cases]


def test_the_reimbursed_value_converts_the_total_at_the_payout_rate(page):
    cases = [([20.400776, "IDR", SGD_OK, {"state": "ok", "rate": 1}], "290,865"), ([20.4, "MYR", SGD_OK, MYR_OK], "64.80"),
             ([20.4, "JPY", SGD_OK, {"state": "ok", "rate": 95.5}], "3,046"), ([20.4, "MYR", LOADING, MYR_OK], "rate…"),
             ([20.4, "MYR", SGD_OK, {"state": "error"}], "no rate")]
    page.goto("/")
    assert page.evaluate("cs => cs.map(([t, p, s, r]) => payoutText(t, p, s, r))", [c for c, _ in cases]) == [
        e for _, e in cases]


def test_the_total_note_takes_the_first_matching_situation(page):
    def counts(n, error, incomplete, pending, open_):
        return {"n": n, "error": error, "incomplete": incomplete, "pending": pending, "open": open_}

    cases = [(counts(3, 1, 1, 1, 3), ["Excludes 1 receipt without a Bank Indonesia rate.", True]),
             (counts(3, 2, 0, 0, 2), ["Excludes 2 receipts without a Bank Indonesia rate.", True]),
             (counts(2, 0, 1, 0, 1), ["Excludes 1 receipt missing a date, currency or amount.", True]),
             (counts(2, 0, 0, 2, 2), ["Waiting for 2 conversions.", False]),
             (counts(1, 0, 0, 1, 1), ["Waiting for 1 conversion.", False]),
             (counts(2, 0, 0, 0, 1), ["2 receipts · 1 still to check", False]),
             (counts(1, 0, 0, 0, 0), ["1 receipt · all checked · ready to download", False]),
             (counts(0, 0, 0, 0, 0), ["", False])]
    page.goto("/")
    assert page.evaluate("cs => cs.map(c => { const t = totalNoteText(c); return [t.text, t.error]; })",
                         [c for c, _ in cases]) == [e for _, e in cases]


INR_DETAIL = "Bank Indonesia Kurs Transaksi does not quote 'INR'; enter its rate manually."


def test_a_failed_rate_row_shows_the_server_detail_and_try_again_unless_unsupported(page):
    cases = [(["INR", {"state": "error", "status": 422, "detail": INR_DETAIL}],
              {"term": "INR Oct 2026", "main": INR_DETAIL, "small": "", "retry": False}),
             (["MYR", {"state": "error", "status": 502, "detail": "X"}],
              {"term": "MYR Oct 2026", "main": "X", "small": "", "retry": True}),
             (["MYR", {"state": "error", "status": 0, "detail": "The app did not answer."}],
              {"term": "MYR Oct 2026", "main": "The app did not answer.", "small": "", "retry": True})]
    page.goto("/")
    assert page.evaluate("([cs, sgd]) => cs.map(([c, e]) => rateRowText(c, '2026-10', e, sgd))",
                         [[c for c, _ in cases], SGD_OK]) == [e for _, e in cases]


def test_the_file_name_comes_from_content_disposition(page):
    cases = [('attachment; filename="Alex-Tan-2026-10-2receipts.xlsx"', "Alex-Tan-2026-10-2receipts.xlsx"),
             ("attachment; filename*=utf-8''Zo%C3%AB-Tan-2026-10-1receipts.xlsx", "Zoë-Tan-2026-10-1receipts.xlsx"),
             ("attachment", "claim.xlsx"), ("", "claim.xlsx"), (None, "claim.xlsx")]
    page.goto("/")
    assert page.evaluate("cs => cs.map(c => fileNameFrom(c))", [c for c, _ in cases]) == [e for _, e in cases]
