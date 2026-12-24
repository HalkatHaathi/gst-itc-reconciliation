"""Planted notices: every month and tax head of a synthetic world is a notice. The explaining invoice set is compared with a count made straight from
the raw rows by exact key (the portal's own way), not through the matcher; the month each cross-month invoice belongs to is compared with the month the world planted."""
from decimal import Decimal as D

from ..leakage import guard
from ..match.run import match
from ..world import full, scorer
from . import rules

HEADS = ("igst", "cgst", "sgst", "total")


def _oracle(w: dict, period: str, head: str) -> set:
    portal = {(p["ctin"], p["inum"], p["period"]): p for p in w["portal"]}
    t = lambda r: D(r["igst"]) + D(r["cgst"]) + D(r["sgst"]) if head == "total" else D(r[head])
    seen, out = set(), set()
    for b in w["register"]:
        if b["period"] != period:
            continue
        k = (b["supplier_gstin"], b["invoice_no"], period)
        p = portal.get(k)
        ok = p is not None and p["itcavl"] == "Y" and k not in seen
        seen.add(k)
        if t(b) - (min(t(b), t(p)) if ok else D(0)) > 0:
            out.add(b["row"])
    return out


def run(seed: int = 101, n: int = 300) -> dict:
    w = full.build_tenant("trader", seed, n)
    books, portal = full.to_recs(w)
    results = match(books, portal)
    avail = {p["id"]: p["itcavl"] == "Y" for p in w["portal"]}
    pidx = {p.id: p for p in portal}
    planted = scorer.timing_months(w)
    tp = fp = fn = notices = 0
    belongs = belongs_right = 0
    worst = D(0)
    for period in w["periods"]:
        for head in HEADS:
            g = guard.from_memory(books, portal, results, avail, period, head)
            got = {i["book_id"] for i in g["invoices"]}
            want = _oracle(w, period, head)
            tp, fp, fn, notices = tp + len(got & want), fp + len(got - want), fn + len(want - got), notices + 1
            worst = max(worst, abs(sum((D(i["excess"]) for i in g["invoices"]), D(0)) - D(g["excess"])))
            pp = {}
            for i in g["invoices"]:
                r = results[("book", i["book_id"])]
                if r.partner_id and not r.duplicate:
                    pp[i["book_id"]] = pidx[r.partner_id].period
            for a in rules.attribute(g["invoices"], period, pp):
                if a["book_id"] in planted:
                    belongs += 1
                    belongs_right += a["belongs_to"] == planted[a["book_id"]]
    return {"synthetic": True, "notices": notices, "tax_heads": list(HEADS), "invoices_flagged": tp + fp, "invoices_that_explain": tp + fn,
            "precision": round(tp / (tp + fp), 4) if tp + fp else None, "recall": round(tp / (tp + fn), 4) if tp + fn else None,
            "planted_cross_month_invoices": belongs, "belongs_to_month_correct": round(belongs_right / belongs, 4) if belongs else None,
            "rows_not_adding_to_total": str(worst),
            "note": "Made-up books and portal. The reference set is counted straight from the raw rows by exact key; the check tests the pipeline's arithmetic and cross-month attribution, not any model."}
