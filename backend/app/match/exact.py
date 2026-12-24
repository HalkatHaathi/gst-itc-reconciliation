"""Exact-tier matching of purchase-register records to GSTR-2B records. Rules only, no model.

Exact means the same supplier GSTIN and the same invoice number (trimmed, case kept) within one
document type. Looser matching is ticket 5. Duplicates are flagged and never paired or merged.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from . import normalise

STATUSES = ("reconciled", "mismatched", "only_in_books", "only_on_portal", "mismatch_in_period")
AMOUNTS = ("taxable", "igst", "cgst", "sgst")
ROUNDING = Decimal(1)  # rupee: suppliers and accounting packages round differently, so amounts this close are the same amount


@dataclass(frozen=True)
class Rec:
    id: int
    side: str  # "book" or "portal"
    period: str
    doc_type: str  # invoice, credit_note or debit_note
    gstin: str
    invno: str
    date: date
    taxable: Decimal
    igst: Decimal
    cgst: Decimal
    sgst: Decimal


@dataclass
class Result:
    status: str
    partner_id: int | None = None
    tier: str | None = None
    duplicate: bool = False
    features: dict = field(default_factory=dict)


def _key(r: Rec):
    return normalise.gstin(r.gstin)[0], normalise.invno(r.invno)[0]


def _flags(r: Rec) -> dict:
    return {"gstin_valid": normalise.gstin(r.gstin)[1], "invno_valid": normalise.invno(r.invno)[1]}


def _group(recs):
    groups = defaultdict(list)
    for r in recs:
        groups[_key(r)].append(r)
    return groups


def _by_year(recs):
    """Suppliers restart their numbers each April, so the same number in another financial year is another bill."""
    years = defaultdict(list)
    for r in recs:
        years[r.date.year - (r.date.month < 4)].append(r)
    return years


def pair(b: Rec, p: Rec, rounding: Decimal = ROUNDING) -> Result:
    # The date is reported, not compared: only supplier, number and amounts decide the status here.
    features = {"date_delta_days": (p.date - b.date).days}
    deltas = {a: str(normalise.paise(getattr(p, a)) - normalise.paise(getattr(b, a))) for a in AMOUNTS
              if normalise.paise(getattr(p, a)) != normalise.paise(getattr(b, a))}
    differs = any(abs(Decimal(d)) > rounding for d in deltas.values())
    if b.period != p.period:
        return Result("mismatch_in_period", p.id, None, False, {**features, "period": {"books": b.period, "portal": p.period}, **({"deltas": deltas} if differs else {})})
    if differs:
        return Result("mismatched", p.id, "exact_key", False, {**features, "deltas": deltas})
    if deltas:
        features["rounding"] = deltas  # kept on the record; the credit used is always the lower of the two
    return Result("reconciled", p.id, "exact", False, features)


def match(books: list[Rec], portal: list[Rec], rounding: Decimal = ROUNDING) -> dict[tuple[str, int], Result]:
    """One Result per input record, keyed by (side, id)."""
    out: dict[tuple[str, int], Result] = {}
    for doc_type in sorted({r.doc_type for r in books + portal}):
        bg = _group([r for r in books if r.doc_type == doc_type])
        pg = _group([r for r in portal if r.doc_type == doc_type])
        sets = []
        for key in bg.keys() | pg.keys():
            bs, ps = bg.get(key, []), pg.get(key, [])
            if len(bs) > 1 or len(ps) > 1:
                by, py = _by_year(bs), _by_year(ps)
                sets += [(by.get(y, []), py.get(y, [])) for y in by.keys() | py.keys()]
            else:
                sets.append((bs, ps))
        for bs, ps in sets:
            if len(bs) > 1 or len(ps) > 1:
                dup = {"duplicate": {"books": len(bs), "portal": len(ps)}}
                for r in bs:
                    out[("book", r.id)] = Result("only_in_books", None, None, True, {**dup, **_flags(r)})
                for r in ps:
                    out[("portal", r.id)] = Result("only_on_portal", None, None, True, {**dup, **_flags(r)})
            elif bs and ps:
                res = pair(bs[0], ps[0], rounding)
                out[("book", bs[0].id)] = Result(res.status, ps[0].id, res.tier, False, {**res.features, **_flags(bs[0])})
                out[("portal", ps[0].id)] = Result(res.status, bs[0].id, res.tier, False, {**res.features, **_flags(ps[0])})
            elif bs:
                out[("book", bs[0].id)] = Result("only_in_books", features=_flags(bs[0]))
            else:
                out[("portal", ps[0].id)] = Result("only_on_portal", features=_flags(ps[0]))
    return out
