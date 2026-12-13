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
