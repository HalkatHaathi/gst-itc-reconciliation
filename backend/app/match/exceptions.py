"""The exception record: everything a cause classifier may look at for one unreconciled purchase-register entry.

Built only from the entry itself and what the matching tiers produced. It carries no cause label and no portal-side
fields beyond the differences the matcher already reported.
"""
from dataclasses import dataclass
from decimal import Decimal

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


def exception_records(books, results, proposals) -> list[ExceptionRecord]:
    """books: Rec list; results: output of exact.match; proposals: output of probable.propose."""
    by_book: dict = {}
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
            dict(f.get("deltas", {})), f.get("date_delta_days"), props[0].tier if props else None, len(props)))
    return out
