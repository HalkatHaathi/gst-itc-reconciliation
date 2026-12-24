"""Probable-match tiers: proposals for records the exact tier could not pair. Rules only, no model.

Nothing here is final. A proposal becomes a pair only when a person confirms it.
Tiers are tried in order for each book record; the first tier with a candidate wins.
"""
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from . import normalise
from .exact import AMOUNTS, Rec

TIERS = ("normalised_number", "value_date", "gstin_fix")
BASE_SCORE = {"normalised_number": Decimal("0.95"), "value_date": Decimal("0.70"), "gstin_fix": Decimal("0.80")}
REASON = {
    "normalised_number": "Same supplier; invoice numbers match once zeros, separators, case and the financial-year part are ignored",
    "value_date": "Same supplier; amounts within tolerance and dates within the window, but the invoice numbers differ",
    "gstin_fix": "Invoice number and amounts agree, but the supplier GSTINs differ by one character and at least one fails its checksum",
}


@dataclass(frozen=True)
class Settings:
    """Explicit, per-tenant tolerances. Amounts are rupees; value_pct is a fraction (0.005 is 0.5%)."""
    value_abs: Decimal = Decimal("1.00")
    value_pct: Decimal = Decimal("0.005")
    date_days: int = 3
    tiers: tuple = TIERS


@dataclass
class Proposal:
    book_id: int
    portal_id: int
    tier: str
    score: Decimal
    evidence: dict


def fy_tokens(d: date) -> tuple[str, str]:
    start = d.year if d.month >= 4 else d.year - 1
    a, b = start % 100, (start + 1) % 100
    return f"{a:02d}-{b:02d}", f"{a:02d}{b:02d}"


def canonical(invno: str, d: date) -> str:
    """Invoice number with case, separators, leading zeros and this financial year's own tokens removed."""
    s = normalise.invno(invno)[0].lower()
    short, joined = fy_tokens(d)
    for token in (f"20{short}", short, joined):  # 2026-27, 26-27 or 2627
        s = re.sub(rf"(?<![0-9]){re.escape(token)}(?![0-9])", "", s)
    return re.sub(r"(?<![0-9])0+(?=[0-9])", "", re.sub(r"[^a-z0-9]", "", s))


def one_edit(a: str, b: str) -> bool:
    """Same length and one substituted character or one adjacent swap."""
    if len(a) != len(b) or a == b:
        return False
    d = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    return len(d) == 1 or (len(d) == 2 and d[1] == d[0] + 1 and a[d[0]] == b[d[1]] and a[d[1]] == b[d[0]])


def _tax(r: Rec) -> Decimal:
    return r.igst + r.cgst + r.sgst


def _close(x: Decimal, y: Decimal, s: Settings) -> bool:
    x, y = normalise.paise(x), normalise.paise(y)
    return abs(x - y) <= max(s.value_abs, s.value_pct * max(abs(x), abs(y)))


def _same_amounts(b: Rec, p: Rec) -> bool:
    return all(normalise.paise(getattr(b, a)) == normalise.paise(getattr(p, a)) for a in AMOUNTS)


def _evidence(tier: str, b: Rec, p: Rec, n: int, s: Settings) -> dict:
    deltas = {a: str(normalise.paise(getattr(p, a)) - normalise.paise(getattr(b, a))) for a in AMOUNTS
              if normalise.paise(getattr(p, a)) != normalise.paise(getattr(b, a))}
    ev = {"reason": REASON[tier], "candidates": n, "deltas": deltas, "date_delta_days": (p.date - b.date).days}
    if tier == "value_date":
        ev["tolerance"] = {"value_abs": str(s.value_abs), "value_pct": str(s.value_pct), "date_days": s.date_days}
    return ev


def propose(books: list[Rec], portal: list[Rec], s: Settings, rejected) -> list[Proposal]:
    """Proposals for unpaired records. `rejected` is a set of (book_id, portal_id) a person already turned down."""
    by_gstin, by_canon, canon = defaultdict(list), defaultdict(list), {}
    for p in portal:
        canon[p.id] = canonical(p.invno, p.date)
        by_gstin[(p.doc_type, normalise.gstin(p.gstin)[0])].append(p)
        if canon[p.id]:
            by_canon[(p.doc_type, canon[p.id])].append(p)

    def normalised_number(b, bg, cb):
        return [p for p in by_gstin[(b.doc_type, bg)] if cb and canon[p.id] == cb]

    def value_date(b, bg, cb):
        return [p for p in by_gstin[(b.doc_type, bg)]
                if _close(b.taxable, p.taxable, s) and _close(_tax(b), _tax(p), s) and abs((p.date - b.date).days) <= s.date_days]

    def gstin_fix(b, bg, cb):
        out = []
        for p in by_canon[(b.doc_type, cb)] if cb else []:
            pg, pvalid = normalise.gstin(p.gstin)
            if pg != bg and one_edit(bg, pg) and _same_amounts(b, p) and not (normalise.gstin(bg)[1] and pvalid):
                out.append(p)
        return out

    tiers = {"normalised_number": normalised_number, "value_date": value_date, "gstin_fix": gstin_fix}
    out = []
    for b in books:
        bg, cb = normalise.gstin(b.gstin)[0], canonical(b.invno, b.date)
        for tier in (t for t in TIERS if t in s.tiers):
            cands = [p for p in tiers[tier](b, bg, cb) if (b.id, p.id) not in rejected]
            if cands:
                score = max(Decimal("0.05"), BASE_SCORE[tier] - Decimal("0.05") * (len(cands) - 1))
                out += [Proposal(b.id, p.id, tier, score, _evidence(tier, b, p, len(cands), s)) for p in cands]
                break
    return out
