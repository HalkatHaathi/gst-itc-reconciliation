"""Claim-versus-portal guard: how much credit the books would claim for a month against what the portal's own copy supports.

Pure arithmetic on Decimals, no model. It leaves blocked or ineligible purchases in `claimed`, as the portal's own comparison does;
`owner.summary` takes them out. The level at which the portal would flag a return is a rule-table value (`claim_comparison_threshold`) and is not
decided here.
"""
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal, InvalidOperation

from ..match import normalise

CENT = Decimal("0.01")
REASON = {
    "only_in_books": "Claimed in the books but not on the portal this month",
    "mismatch_in_period": "The portal has it, but in a different month",
    "mismatched": "The portal supports less than the books claim, or has it under a different tax type",
    "reconciled": "The portal shows the credit as not available",
    "rounding": "A small rounding difference, within what your company accepts",
    "duplicate": "A duplicate entry: the same supplier and invoice number are already counted",
}


@dataclass(frozen=True)
class Item:
    book_id: int
    invoice_no: str
    gstin: str
    invoice_date: date
    claimed: Decimal
    status: str  # reconciled, mismatched, only_in_books, mismatch_in_period or duplicate
    supported: Decimal


def _s(x: Decimal) -> str:
    return f"{x.quantize(CENT):.2f}"


def compute(items: list[Item], unclaimed_on_portal: Decimal = Decimal(0)) -> dict:
    rows, claimed, supported = [], Decimal(0), Decimal(0)
    for i in items:
        sup = min(i.supported, i.claimed)
        claimed += i.claimed
        supported += sup
        if i.claimed - sup > 0:
            rows.append({"book_id": i.book_id, "invoice_no": i.invoice_no, "gstin": i.gstin, "invoice_date": i.invoice_date.isoformat(), "status": i.status,
                         "claimed": _s(i.claimed), "supported": _s(sup), "excess": _s(i.claimed - sup), "reason": REASON["rounding" if i.status == "reconciled" and sup > 0 else i.status] if i.status in REASON else i.status})
    rows.sort(key=lambda r: (-Decimal(r["excess"]), r["book_id"]))
    return {"claimed": _s(claimed), "supported": _s(supported), "excess": _s(sum((Decimal(r["excess"]) for r in rows), Decimal(0))),
            "unclaimed_on_portal": _s(unclaimed_on_portal), "invoices": rows}


def _key(gstin: str, invno: str) -> tuple:
    return normalise.gstin(gstin)[0], normalise.invno(invno)[0]


def _credit_duplicates(items: list[Item], find) -> tuple[list[Item], set]:
    """The matcher pairs neither copy of a duplicated invoice. The portal still supports it once, so the first copy gets that support and
    the others are all excess. `find(item)` returns (portal id, portal tax, credit available) for the portal record with the same key, or None."""
    out, used, seen = [], set(), set()
    for i in items:
        if i.status == "duplicate":
            k = _key(i.gstin, i.invoice_no)
            hit = find(i) if k not in seen else None
            seen.add(k)
            if hit and hit[2]:
                used.add(hit[0])
                i = replace(i, supported=min(i.claimed, hit[1]))
        out.append(i)
    return out, used


def _tax(r, head: str = "total") -> Decimal:
    return r.igst + r.cgst + r.sgst if head == "total" else getattr(r, head)


SPLIT = ("igst", "cgst", "sgst")


def _cover(book: dict, portal: dict, head: str) -> Decimal:
    """How much of a bill's tax the portal's copy supports. "each" is what can be claimed: one tax type never stands in for another.
    "total" nets them against each other, as a notice about total credit does."""
    if head == "total":
        return min(sum(book.values()), sum(portal.values()))
    return sum((min(book[h], portal[h]) for h in (SPLIT if head == "each" else (head,))), Decimal(0))


def from_memory(books, portal, results, available: dict, period: str, head: str = "each") -> dict:
    """books and portal are Rec lists, results the exact matcher's output, available maps portal id to 'credit available'."""
    tx = lambda r: _tax(r, "total" if head == "each" else head)  # noqa: E731
    split = lambda r: {h: getattr(r, h) for h in SPLIT}  # noqa: E731
    bidx = {b.id: b for b in books}
    cover = lambda b, p: _cover(split(b), split(p), head)  # noqa: E731
    pidx = {p.id: p for p in portal}
    items = []
    for b in books:
        if b.period != period or b.doc_type == "credit_note":
            continue
        r = results[("book", b.id)]
        status = "duplicate" if r.duplicate else r.status
        sup = Decimal(0)
        p = pidx.get(r.partner_id) if r.partner_id and not r.duplicate else None
        if p and r.status in ("reconciled", "mismatched") and p.period == b.period and available.get(p.id, True):
            sup = cover(b, p)
        items.append(Item(b.id, b.invno, b.gstin, b.date, tx(b), status, sup))
    same = {}
    for p in portal:
        if p.period == period and p.doc_type != "credit_note":
            same.setdefault(_key(p.gstin, p.invno), p)
    items, used = _credit_duplicates(items, lambda i: (lambda p: (p.id, cover(bidx[i.book_id], p), available.get(p.id, True)) if p else None)(same.get(_key(i.gstin, i.invoice_no))))
    free = sum((tx(p) for p in portal if p.period == period and p.id not in used and results[("portal", p.id)].status == "only_on_portal"), Decimal(0))
    return compute(items, free)


HEADS = {"each": "{a}igst + {a}cgst + {a}sgst", "total": "{a}igst + {a}cgst + {a}sgst", "igst": "{a}igst", "cgst": "{a}cgst", "sgst": "{a}sgst"}


def from_db(conn, tenant_id: int, period: str, head: str = "each") -> dict:
    return compute(*load(conn, tenant_id, period, head))


def load(conn, tenant_id: int, period: str, head: str = "each") -> tuple[list[Item], Decimal]:
    """Every books entry of the month with what the portal supports of it, and the credit on the portal that is not in the books. head is each, total, igst, cgst or sgst; see _cover."""
    if head not in HEADS:
        raise ValueError("Unknown tax head")
    e = lambda a: HEADS[head].format(a=a)
    rows = conn.execute(
        f"select b.id, b.invoice_no, b.supplier_gstin, b.invoice_date, {e('b.')} as tax, s.status, s.duplicate,"
        f" p.period as p_period, {e('p.')} as p_tax, p.itc_available, b.igst, b.cgst, b.sgst, p.igst as p_igst, p.cgst as p_cgst, p.sgst as p_sgst"
        " from book_record b join match_status s on s.side = 'book' and s.record_id = b.id"
        " left join portal_record p on p.id = s.partner_id and not s.duplicate"
        " where b.tenant_id = %s and b.period = %s and b.doc_type <> 'credit_note' order by b.id", (tenant_id, period)).fetchall()
    items = []
    split = {r["id"]: {h: r[h] for h in SPLIT} for r in rows}
    theirs = lambda r, pre="": {h: r[pre + h] for h in SPLIT}  # noqa: E731
    for r in rows:
        sup = Decimal(0)
        if r["status"] in ("reconciled", "mismatched") and r["p_tax"] is not None and r["p_period"] == period and r["itc_available"] == "Y":
            sup = _cover(split[r["id"]], theirs(r, "p_"), head)
        items.append(Item(r["id"], r["invoice_no"], r["supplier_gstin"], r["invoice_date"], r["tax"], "duplicate" if r["duplicate"] else r["status"], sup))
    rows = conn.execute(f"select id, supplier_gstin, invoice_no, igst, cgst, sgst, itc_available from portal_record where tenant_id = %s and period = %s and doc_type <> 'credit_note' order by id", (tenant_id, period)).fetchall()
    same = {}
    for p in rows:
        same.setdefault(_key(p["supplier_gstin"], p["invoice_no"]), p)
    items, used = _credit_duplicates(items, lambda i: (lambda p: (p["id"], _cover(split[i.book_id], theirs(p), head), p["itc_available"] == "Y") if p else None)(same.get(_key(i.gstin, i.invoice_no))))
    free = conn.execute(
        f"select p.id, {e('p.')} as t from portal_record p join match_status s on s.side = 'portal' and s.record_id = p.id"
        " where p.tenant_id = %s and p.period = %s and s.status = 'only_on_portal' and p.doc_type <> 'credit_note'", (tenant_id, period)).fetchall()
    return items, sum((r["t"] for r in free if r["id"] not in used), Decimal(0))


NOTES = """
with side as (
    -- a note on the portal, with the books entry it is paired or likely paired with
    select distinct on (p.id) p.id as pid, b.id as bid, p.igst as pi, p.cgst as pc, p.sgst as ps, coalesce(b.igst, 0) as bi, coalesce(b.cgst, 0) as bc, coalesce(b.sgst, 0) as bs, p.period as here, b.period as other
    from portal_record p left join match_status s on s.side = 'portal' and s.record_id = p.id left join match_proposal m on m.portal_id = p.id and m.state = 'pending'
    left join book_record b on b.id = coalesce(s.partner_id, m.book_id)
    where p.tenant_id = %(t)s and p.period = %(p)s and p.doc_type = 'credit_note' order by p.id, m.score desc
), mine as (
    select distinct on (b.id) b.id as bid, b.igst as bi, b.cgst as bc, b.sgst as bs, coalesce(p.igst, 0) as pi, coalesce(p.cgst, 0) as pc, coalesce(p.sgst, 0) as ps, b.period as here, p.period as other
    from book_record b left join match_status s on s.side = 'book' and s.record_id = b.id left join match_proposal m on m.book_id = b.id and m.state = 'pending'
    left join portal_record p on p.id = coalesce(s.partner_id, m.portal_id)
    where b.tenant_id = %(t)s and b.period = %(p)s and b.doc_type = 'credit_note'
      -- entered twice: counted once, and not at all if the supplier's own copy is counted above
      and not (coalesce(s.duplicate, false) and exists (
          select 1 from book_record o where o.tenant_id = b.tenant_id and o.period = b.period and o.doc_type = 'credit_note' and o.supplier_gstin = b.supplier_gstin and o.invoice_no = b.invoice_no and o.id < b.id
          union all select 1 from portal_record o where o.tenant_id = b.tenant_id and o.period = b.period and o.doc_type = 'credit_note' and o.supplier_gstin = b.supplier_gstin and o.invoice_no = b.invoice_no))
    order by b.id, m.score desc
)
select greatest(pi, bi) as igst, greatest(pc, bc) as cgst, greatest(ps, bs) as sgst from side where other is null or other >= here
union all
select greatest(pi, bi), greatest(pc, bc), greatest(ps, bs) from mine where other is null or other > here
"""


def credit_notes(conn, tenant_id: int, period: str) -> list[dict]:
    """What credit notes take off this month, one row per note. The higher of the two sides counts, whether or not the other side has it yet, and a note
    the two sides hold in different months comes off once, in the earlier one."""
    return conn.execute(NOTES, {"t": tenant_id, "p": period}).fetchall()


def threshold_flag(rule, excess: str, supported: str) -> bool | None:
    """True or False only when a Verified threshold of the form {"rupees": n} and/or {"percent": n} exists; otherwise None."""
    if not rule.usable or not isinstance(rule.value, dict):
        return None
    try:
        ex, sup = Decimal(excess), Decimal(supported)
        over = []
        if "rupees" in rule.value:
            over.append(ex > Decimal(str(rule.value["rupees"])))
        if "percent" in rule.value:
            over.append(ex > 0 and (sup == 0 or ex * 100 / sup > Decimal(str(rule.value["percent"]))))
    except (InvalidOperation, ValueError):
        return None
    return any(over) if over else None
