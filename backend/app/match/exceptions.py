"""The exception record: everything a cause classifier may look at for one unreconciled purchase-register entry.

Built only from the entry itself and what the matching tiers produced. It carries no cause label and no portal-side
fields beyond the differences the matcher already reported.
"""
import re
from dataclasses import dataclass
from decimal import Decimal

from .probable import one_edit

EXCEPTION_STATUSES = ("only_in_books", "mismatched", "mismatch_in_period")


@dataclass(frozen=True)
class ExceptionRecord:
    book_id: int
    status: str
    duplicate: bool
    gstin_valid: bool
    invno_valid: bool
    invno: str
    taxable: Decimal
    deltas: dict  # portal minus books, per amount field, as the matcher reported them
    date_delta_days: int | None
    proposal_tier: str | None  # tier of the probable-match proposal for this entry, if any
    proposal_candidates: int
    number_match: str | None = None  # how the entry's number compares with the look-alike's, see number_match()

    @property
    def lookalike(self) -> bool:
        """A portal record that could be this very bill: a proposal whose number is not a different one altogether."""
        return bool(self.proposal_tier) and self.number_match != "different"


def number_match(tier: str, book: str, portal: list[str]) -> str:
    """same: equal once style is ignored. one_char: a single slip. same_serial: other prefix, same last number. different: none of these."""
    if tier != "value_date":
        return "same"  # the other tiers propose only on an equal number
    serial = lambda s: ([""] + re.findall(r"\d+", s))[-1].lstrip("0")
    mine = book.strip().upper()
    if any(one_edit(mine, p.strip().upper()) for p in portal):
        return "one_char"
    return "same_serial" if serial(mine) and any(serial(p) == serial(mine) for p in portal) else "different"


def exception_records(books, results, proposals, portal) -> list[ExceptionRecord]:
    """books: Rec list; results: output of exact.match; proposals: output of probable.propose; portal: Rec list."""
    by_book: dict = {}
    numbers = {p.id: p.invno for p in portal}
    for p in proposals:
        by_book.setdefault(p.book_id, []).append(p)
    out = []
    for b in books:
        r = results[("book", b.id)]
        if r.status not in EXCEPTION_STATUSES:
            continue
        props = by_book.get(b.id, [])
        f = r.features
        out.append(ExceptionRecord(
            b.id, r.status, r.duplicate, f.get("gstin_valid", True), f.get("invno_valid", True), b.invno, b.taxable,
            dict(f.get("deltas", {})), f.get("date_delta_days"), props[0].tier if props else None, len(props),
            number_match(props[0].tier, b.invno, [numbers[p.portal_id] for p in props]) if props else None))
    return out
