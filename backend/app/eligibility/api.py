import calendar
import re
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from psycopg.types.json import Jsonb

from ..audit import audit
from ..auth import User, current_user, require
from ..db import connect
from ..law import checker, store
from ..law.embed import EmbedderUnavailable
from ..policy import check as policy_check
from ..rules.table import lookup
from . import blocked, classify, evalset
from .answers import answers, supplier_key
from .categories import CATEGORIES, norm_ledger

router = APIRouter()
RULE = "blocked_credit_list_17_5"
NOTE = "Working paper. A category from a model is a proposal; the rule is read from the rule table and carries its state."


def _month(conn, user: User, month_id: int):
    row = conn.execute("select period from month where id = %s and tenant_id = %s", (month_id, user.tenant_id)).fetchone()
    if not row:
        raise HTTPException(404, "No such month")
    y, m = int(row["period"][:4]), int(row["period"][5:7])
    return row["period"], date(y, m, calendar.monthrange(y, m)[1])


def cite(conn, category: str, as_of: date) -> tuple[dict | None, str | None]:
    """The stored passage nearest to the category, or (None, why). A citation that does not resolve is a hard failure for that result."""
    try:
        hits = store.search(conn, f"blocked credit not available {CATEGORIES[category]}", as_of, "hybrid", 5)
    except EmbedderUnavailable:
        return None, "Law search was not available when this ran, so nothing is cited. Run it again later"
    if not hits:
        return None, "No law text is stored for this date yet, so there is nothing to cite"
    hits = [h for h in hits if checker.relevant(h, classify.KEYWORDS[category])]
    if not hits:
        return None, "No stored passage is clearly about this kind of purchase, so none is cited"
    h = hits[0]
    flat = " ".join(h["text"].split())
    at = re.search(rf"\b({'|'.join(classify.KEYWORDS[category])})", flat, re.I).start()  # quote the words that make it about this purchase
    quote = flat[flat.rfind(" ", 0, max(at - 50, 0)) + 1:][:160]
    c = {"chunk_id": h["chunk_id"], "quote": quote, "title": h["title"], "url": h["url"], "section_ref": h["section_ref"]}
    store.require_citations(conn, [c], as_of)
    return c, None


def _policy_map(conn, tenant_id: int) -> dict:
    _, entries = policy_check.current(conn, tenant_id)
    m = entries.get("ledger_category_map") or {}
    return {norm_ledger(k): v for k, v in m.items() if v in CATEGORIES}


def run_month(conn, user: User, month_id: int) -> dict:
    period, as_of = _month(conn, user, month_id)
    rule = lookup(conn, RULE, as_of, user.tenant_id)
    human = {r["ledger_key"]: r["category"] for r in conn.execute("select ledger_key, category from expense_category_map where tenant_id = %s", (user.tenant_id,)).fetchall()}
    pol = _policy_map(conn, user.tenant_id)
    said = answers(conn, user.tenant_id)
    asked: dict = {}
    cites: dict = {}
    n_calls = 0
    rows = conn.execute("select id, supplier_gstin, supplier_name, ledger, narration, igst + cgst + sgst as tax from book_record where tenant_id = %s and period = %s and doc_type <> 'credit_note' order by id", (user.tenant_id, period)).fetchall()
    conn.execute("delete from eligibility_result where tenant_id = %s and period = %s and check_name = 'blocked_credit'", (user.tenant_id, period))
    for r in rows:
        key = norm_ledger(r["ledger"])
        who = said.get(supplier_key(r["supplier_gstin"], r["supplier_name"]))
        if who == "business" or who in CATEGORIES:  # the owner was asked about this supplier
            cat, src, p, route = "NONE" if who == "business" else who, "tenant mapping", None, None
        elif key in human:
            cat, src, p, route = human[key], "tenant mapping", None, None
        elif key in pol:
            cat, src, p, route = pol[key], "policy mapping", None, None
        else:
            k = (r["ledger"], r["narration"] or "")
            if k not in asked:
                asked[k] = classify.choose_category(r["ledger"], r["narration"] or "")
                n_calls += 1
            a = asked[k]
            cat, src, p, route = a["category"], a["source"], a["p"], a["route"]
        res = blocked.apply(cat, src, rule)
        citation, why = None, None
        if cat in CATEGORIES and cat != "NONE":
            if cat not in cites:
                try:
                    cites[cat] = cite(conn, cat, as_of)
                except store.UnresolvedCitation:
                    cites[cat] = (None, "unresolved")
            citation, why = cites[cat]
            if why == "unresolved":  # hard failure: nothing is shown as law that cannot be found in the corpus
                res = {"outcome": "needs_person", "state": "Could not check", "reasons": ["A citation for this category did not resolve to a stored passage, so a person must check it"]}
                citation = None
            elif why:
                res["reasons"].append(why)
        conn.execute(
            "insert into eligibility_result (tenant_id, book_id, period, category, category_source, p, route, outcome, amount, rule_key, rule_state, state, citation, reasons)"
            " values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (user.tenant_id, r["id"], period, cat, src, p, route, res["outcome"], r["tax"], RULE, rule.state, res["state"], Jsonb(citation) if citation else None, Jsonb(res["reasons"])))
    audit(conn, user, "eligibility.run", "month", month_id, None, {"period": period, "records": len(rows), "model_questions": n_calls, "rule_state": rule.state})
    return {"records": len(rows), "model_questions": n_calls}


@router.post("/api/months/{month_id}/eligibility/run")
def run(month_id: int, user: User = Depends(require("executive", "approver", "ca"))):
    with connect() as conn:
        return run_month(conn, user, month_id)


@router.get("/api/months/{month_id}/eligibility")
def view(month_id: int, outcome: str | None = None, limit: int = Query(200, ge=1, le=1000), user: User = Depends(current_user)):
    with connect() as conn:
        period, as_of = _month(conn, user, month_id)
        rule = lookup(conn, RULE, as_of, user.tenant_id)
        extra, args = ("and e.outcome = %s", (outcome,)) if outcome else ("", ())
        items = conn.execute(
            "select e.book_id, b.invoice_no, b.supplier_name, b.ledger, b.narration, e.category, e.category_source, e.p::float as p, e.route, e.outcome, e.amount::text as amount,"
            " e.rule_key, e.rule_state, e.state, e.citation, e.reasons from eligibility_result e join book_record b on b.id = e.book_id"
            f" where e.tenant_id = %s and e.period = %s and e.check_name = 'blocked_credit' {extra} order by e.amount desc, e.book_id limit %s", (user.tenant_id, period, *args, limit)).fetchall()
        summary = conn.execute(
            "select outcome, category_source, count(*) as n, coalesce(sum(amount), 0)::text as amount from eligibility_result where tenant_id = %s and period = %s and check_name = 'blocked_credit'"
            " group by outcome, category_source order by outcome, category_source", (user.tenant_id, period)).fetchall()
    return {"period": period, "note": NOTE, "rule": {"key": RULE, "state": rule.state, "reason": rule.reason, "value": rule.value if rule.usable else None, "as_of": as_of.isoformat()},
            "summary": summary, "items": items}


class Mapping(BaseModel):
    ledger: str
    category: str
    note: str | None = None


@router.put("/api/eligibility/mappings")
def put_mapping(body: Mapping, user: User = Depends(require("executive", "approver", "ca"))):
    if body.category not in CATEGORIES:
        raise HTTPException(422, "Category must be one of: " + ", ".join(CATEGORIES))
    if not body.ledger.strip():
        raise HTTPException(422, "A ledger name is needed")
    key = norm_ledger(body.ledger)
    with connect() as conn:
        before = conn.execute("select category from expense_category_map where tenant_id = %s and ledger_key = %s", (user.tenant_id, key)).fetchone()
        conn.execute(
            "insert into expense_category_map (tenant_id, ledger_key, ledger, category, note, set_by, set_role) values (%s,%s,%s,%s,%s,%s,%s)"
            " on conflict (tenant_id, ledger_key) do update set category = excluded.category, note = excluded.note, set_by = excluded.set_by, set_role = excluded.set_role, set_at = now()",
            (user.tenant_id, key, body.ledger.strip(), body.category, body.note, user.id, user.role))
        audit(conn, user, "eligibility.map", "expense_category_map", key, {"category": before["category"]} if before else None, {"category": body.category, "note": body.note})
    return {"ledger": body.ledger.strip(), "category": body.category}


@router.get("/api/eligibility/mappings")
def mappings(user: User = Depends(current_user)):
    with connect() as conn:
        rows = conn.execute("select m.ledger, m.category, m.note, m.set_role, m.set_at, u.email as set_by from expense_category_map m left join app_user u on u.id = m.set_by where m.tenant_id = %s order by m.ledger", (user.tenant_id,)).fetchall()
        pol = _policy_map(conn, user.tenant_id)
    return {"confirmed": [{**r, "set_at": r["set_at"].isoformat()} for r in rows], "from_policy": pol, "categories": CATEGORIES}


@router.get("/api/eligibility/eval")
def eval_report(user: User = Depends(require("approver", "ca"))):
    return evalset.baselines()


