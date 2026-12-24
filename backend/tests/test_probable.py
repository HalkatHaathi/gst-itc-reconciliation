from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.match.exact import Rec
from app.match.probable import Settings, canonical, propose

G1 = "27AAPFU0939F1ZV"  # valid checksum
G1_TYPO = "27AAPFU0939F1ZW"  # one character off, fails the checksum
NOV = date(2026, 11, 5)


def rec(i, side, no, g=G1, taxable="1000.00", igst="180.00", doc="invoice", d=NOV):
    return Rec(i, side, "2026-11", doc, g, no, d, Decimal(taxable), Decimal(igst), Decimal(0), Decimal(0))


def one(books, portal, settings=Settings(), rejected=frozenset()):
    return propose(books, portal, settings, rejected)


@pytest.mark.parametrize("book,portal", [
    ("INV-145", "INV-00145"),        # leading zeros
    ("INV/145", "INV-145"),          # separator
    ("inv-145", "INV-145"),          # case
    ("ABC/26-27/0145", "ABC/2627/0145"),  # financial year compact
    ("ABC/26-27/0145", "ABC/0145"),  # financial year dropped
    ("145/26-27", "26-27/145"),      # financial year moved
    ("ABC-26-27-0145", "ABC/26-27/0145"),
])
def test_messy_numbers_become_normalised_number_proposals(book, portal):
    props = one([rec(1, "book", book)], [rec(10, "portal", portal)])
    assert [(p.book_id, p.portal_id, p.tier) for p in props] == [(1, 10, "normalised_number")]
    assert props[0].score == Decimal("0.95")


def test_different_numbers_are_not_proposed_on_number_alone():
    assert one([rec(1, "book", "INV-145")], [rec(10, "portal", "INV-146", taxable="9999.00", igst="1800.00")]) == []
    assert canonical("INV-14", NOV) != canonical("INV-140", NOV)


def test_a_real_number_that_looks_like_a_year_is_not_stripped():
    # 2026 is not the financial-year token for November 2026 (that is 26-27 / 2627).
    assert canonical("GST/2026/145", NOV) == "gst2026145"
    assert canonical("2627/145", NOV) == canonical("26-27/145", NOV) == "145"


def test_hard_prefix_swap_falls_to_value_and_date():
    props = one([rec(1, "book", "INV-145")], [rec(10, "portal", "GST/2026/145")])
    assert [(p.tier, p.score) for p in props] == [("value_date", Decimal("0.70"))]


def test_value_date_respects_the_date_window_and_tolerance_settings():
    far = rec(10, "portal", "X-1", d=NOV + timedelta(days=4))
    assert one([rec(1, "book", "A-9")], [far]) == []
    assert one([rec(1, "book", "A-9")], [far], Settings(date_days=5))
    off = rec(10, "portal", "X-1", taxable="1000.50", igst="180.09")
    assert one([rec(1, "book", "A-9")], [off])  # inside the default tolerance
    assert one([rec(1, "book", "A-9")], [off], Settings(value_abs=Decimal(0), value_pct=Decimal(0))) == []


def test_a_disabled_tier_is_skipped():
    s = Settings(tiers=("normalised_number",))
    assert one([rec(1, "book", "INV-145")], [rec(10, "portal", "GST/2026/145")], s) == []


def test_first_tier_with_a_candidate_wins():
    portal = [rec(10, "portal", "INV-00145"), rec(11, "portal", "OTHER-7")]
    props = one([rec(1, "book", "INV-145")], portal)
    assert [(p.portal_id, p.tier) for p in props] == [(10, "normalised_number")]


def test_ambiguity_is_flagged_and_lowers_the_score():
    portal = [rec(10, "portal", "INV-00145"), rec(11, "portal", "INV/145")]
    props = one([rec(1, "book", "INV-145")], portal)
    assert len(props) == 2 and all(p.evidence["candidates"] == 2 and p.score == Decimal("0.90") for p in props)


def test_gstin_typo_is_proposed_only_when_number_and_amounts_agree():
    props = one([rec(1, "book", "INV-145", g=G1_TYPO)], [rec(10, "portal", "INV-145")])
    assert [(p.tier, p.score) for p in props] == [("gstin_fix", Decimal("0.80"))]
    assert one([rec(1, "book", "INV-145", g=G1_TYPO)], [rec(10, "portal", "INV-145", taxable="5000.00", igst="900.00")]) == []


def test_documents_of_different_types_are_never_proposed():
    assert one([rec(1, "book", "INV-145", doc="credit_note")], [rec(10, "portal", "INV-00145")]) == []


def test_rejected_pairs_are_not_proposed_again():
    assert one([rec(1, "book", "INV-145")], [rec(10, "portal", "INV-00145")], rejected={(1, 10)}) == []


def test_evidence_carries_the_reason_and_the_differences():
    p = one([rec(1, "book", "INV-145")], [rec(10, "portal", "INV-00145", taxable="1000.50", igst="180.09")])[0]
    assert p.evidence["deltas"] == {"taxable": "0.50", "igst": "0.09"} and p.evidence["date_delta_days"] == 0 and p.evidence["reason"]
