from datetime import date
from decimal import Decimal

from app.match.exact import Rec, match
from app.match.normalise import gstin, invno, paise

G1 = "27AAPFU0939F1ZV"  # valid checksum


def rec(i, side, no="INV-1", g=G1, taxable="1000.00", igst="180.00", cgst="0", sgst="0",
        period="2026-11", doc="invoice", d=date(2026, 11, 5)):
    return Rec(i, side, period, doc, g, no, d, Decimal(taxable), Decimal(igst), Decimal(cgst), Decimal(sgst))


def status(res, side, i):
    return res[(side, i)].status


def test_normalisers():
    assert gstin("  27aapfu0939f1zv ") == (G1, True)
    assert gstin("27AAPFU0939F1ZW")[1] is False
    assert invno(" INV-1 ") == ("INV-1", True)
    assert invno("A" * 17)[1] is False and invno("INV 1")[1] is False and invno("INV_1")[1] is False
    assert paise(Decimal("100.005")) == Decimal("100.01") and paise(Decimal("100.0")) == paise(Decimal("100.00"))


def test_exact_pair_is_reconciled_on_both_sides():
    res = match([rec(1, "book")], [rec(10, "portal")])
    assert status(res, "book", 1) == status(res, "portal", 10) == "reconciled"
    assert res[("book", 1)].partner_id == 10 and res[("portal", 10)].partner_id == 1


def test_whitespace_and_gstin_case_do_not_break_an_exact_match():
    res = match([rec(1, "book", no=" INV-1 ", g=G1.lower())], [rec(10, "portal")])
    assert status(res, "book", 1) == "reconciled"


def test_same_key_different_values_is_mismatched_with_deltas():
    res = match([rec(1, "book")], [rec(10, "portal", taxable="990.00", igst="178.20")])
    r = res[("book", 1)]
    assert r.status == "mismatched" and r.partner_id == 10
    assert r.features["deltas"] == {"taxable": "-10.00", "igst": "-1.80"}


def test_amounts_equal_after_rounding_to_paise():
    res = match([rec(1, "book", taxable="1000.004")], [rec(10, "portal", taxable="1000.00")])
    assert status(res, "book", 1) == "reconciled"


def test_only_in_books_and_only_on_portal():
    res = match([rec(1, "book", no="A-1")], [rec(10, "portal", no="B-1")])
    assert status(res, "book", 1) == "only_in_books" and res[("book", 1)].partner_id is None
    assert status(res, "portal", 10) == "only_on_portal"


def test_invoice_number_is_exact_so_case_difference_is_not_matched_here():
    res = match([rec(1, "book", no="inv-1")], [rec(10, "portal", no="INV-1")])
    assert (status(res, "book", 1), status(res, "portal", 10)) == ("only_in_books", "only_on_portal")


def test_same_key_in_a_different_return_period_is_mismatch_in_period():
    res = match([rec(1, "book", period="2026-11")], [rec(10, "portal", period="2026-12")])
    assert status(res, "book", 1) == status(res, "portal", 10) == "mismatch_in_period"
    assert res[("book", 1)].features["period"] == {"books": "2026-11", "portal": "2026-12"}


def test_duplicates_are_flagged_on_either_side_and_never_paired():
    res = match([rec(1, "book"), rec(2, "book")], [rec(10, "portal")])
    for side, i in (("book", 1), ("book", 2), ("portal", 10)):
        assert res[(side, i)].duplicate and res[(side, i)].partner_id is None
    res = match([rec(1, "book")], [rec(10, "portal"), rec(11, "portal")])
    assert all(res[k].duplicate for k in res) and all(r.partner_id is None for r in res.values())


def test_duplicate_flag_is_only_on_the_duplicated_key():
    res = match([rec(1, "book"), rec(2, "book"), rec(3, "book", no="OTHER-1")], [rec(10, "portal", no="OTHER-1")])
    assert not res[("book", 3)].duplicate and status(res, "book", 3) == "reconciled"


def test_credit_notes_are_matched_in_their_own_pass():
    books = [rec(1, "book", no="CN-1", doc="credit_note"), rec(2, "book", no="CN-1", doc="invoice")]
    portal = [rec(10, "portal", no="CN-1", doc="credit_note")]
    res = match(books, portal)
    assert res[("book", 1)].partner_id == 10 and status(res, "book", 1) == "reconciled"
    assert status(res, "book", 2) == "only_in_books"  # an invoice never pairs with a credit note
    assert not res[("book", 2)].duplicate  # same number in another document type is not a duplicate


def test_invalid_identifiers_are_flagged_but_still_processed():
    res = match([rec(1, "book", g="27AAPFU0939F1ZW", no="BAD NUMBER")], [rec(10, "portal", g="27AAPFU0939F1ZW", no="BAD NUMBER")])
    r = res[("book", 1)]
    assert r.status == "reconciled" and r.features["gstin_valid"] is False and r.features["invno_valid"] is False


def test_every_input_record_gets_exactly_one_result():
    books = [rec(i, "book", no=f"N-{i}") for i in range(1, 6)]
    portal = [rec(100 + i, "portal", no=f"N-{i}") for i in range(3, 8)]
    res = match(books, portal)
    assert len(res) == 10 and set(res) == {("book", i) for i in range(1, 6)} | {("portal", 100 + i) for i in range(3, 8)}
