from decimal import Decimal

from psycopg.types.json import Jsonb

from ..baseline import local
from ..match.exceptions import EXCEPTION_STATUSES, ExceptionRecord, number_match
from . import actions, evidence, second
from .router import route, settle


def supplier_states(conn, tenant_id: int, period: str) -> dict:
    """book_id -> not_filed, in_2b or absent: what is known about the supplier of each books entry this month."""
    return {r["id"]: r["s"] for r in conn.execute(
        "select b.id, case when exists (select 1 from portal_record p where p.tenant_id = b.tenant_id and p.period = b.period and p.supplier_gstin = b.supplier_gstin) then 'in_2b'"
        " when exists (select 1 from supplier_filing f where f.tenant_id = b.tenant_id and f.period = b.period and f.gstin = b.supplier_gstin and f.state = 'not_filed') then 'not_filed'"
        " else 'absent' end as s from book_record b where b.tenant_id = %s and b.period = %s", (tenant_id, period)).fetchall()}


def thresholds(conn, head: str = "cause") -> dict:
    return conn.execute("select high::float as high, low::float as low, provisional, model_version from router_threshold where head = %s", (head,)).fetchone()


def load_exceptions(conn, tenant_id: int, period: str):
    """Yields (ExceptionRecord, partner row or None, candidate portal rows) for every unreconciled books entry."""
    rows = conn.execute(
        "select b.id, b.invoice_no, b.taxable, s.status, s.duplicate, s.features, s.partner_id"
        " from match_status s join book_record b on s.side = 'book' and b.id = s.record_id"
        " where s.tenant_id = %s and b.period = %s and b.doc_type <> 'credit_note' and s.status = any(%s) order by b.id", (tenant_id, period, list(EXCEPTION_STATUSES))).fetchall()
    ids = {r["partner_id"] for r in rows if r["partner_id"]}
    props: dict = {}
    for pr in conn.execute("select book_id, portal_id, tier from match_proposal where tenant_id = %s and state = 'pending' order by id", (tenant_id,)):
        props.setdefault(pr["book_id"], []).append(pr)
        ids.add(pr["portal_id"])
    portal = {p["id"]: p for p in conn.execute(
        "select id, invoice_no, taxable::text as taxable from portal_record where id = any(%s)", (list(ids),)).fetchall()}
    for r in rows:
        f, mine = r["features"], props.get(r["id"], [])
        rec = ExceptionRecord(r["id"], r["status"], r["duplicate"], f.get("gstin_valid", True), f.get("invno_valid", True), r["invoice_no"],
                              Decimal(r["taxable"]), dict(f.get("deltas", {})), f.get("date_delta_days"), mine[0]["tier"] if mine else None, len(mine),
                              number_match(mine[0]["tier"], r["invoice_no"], [portal[m["portal_id"]]["invoice_no"] for m in mine]) if mine else None)
        yield rec, portal.get(r["partner_id"]), [portal[m["portal_id"]] for m in mine]


def explain_month(conn, tenant_id: int, period: str, select=evidence.select_citations, use_model: bool = True) -> dict:
    """Explains every exception that has no human decision yet. Pending explanations are replaced; decided ones are kept.
    use_model=False makes no outside model call, and keeps what a model already said where neither the cause nor the evidence changed."""
    cfg = thresholds(conn)
    decided = {r["book_id"] for r in conn.execute("select book_id from explanation where tenant_id = %s and state <> 'pending'", (tenant_id,))}
    old = {r["book_id"]: r for r in conn.execute("select book_id, cause, supplied, queue, queue_reason, opinion, narration from explanation where tenant_id = %s and period = %s and state = 'pending'", (tenant_id, period)).fetchall()}
    conn.execute("delete from explanation where tenant_id = %s and period = %s and state = 'pending'", (tenant_id, period))
    by_queue = {"proposal": 0, "second_opinion": 0, "human": 0}
    stats = {"invented_citations": 0, "narrations": 0, "rejected_narrations": 0}
    known = supplier_states(conn, tenant_id, period)
    for rec, partner, cands in load_exceptions(conn, tenant_id, period):
        if rec.book_id in decided:
            continue
        ev = evidence.supplied(rec, partner, cands)
        cause, p = settle(*local.choose_cause(rec), rec.status, rec.duplicate, known[rec.book_id], rec.lookalike)
        action = actions.ACTIONS[cause]
        if cause == "UNKNOWN" and rec.status == "only_in_books" and known[rec.book_id] in actions.MISSING:
            action = actions.MISSING[known[rec.book_id]]
        version = local.VERSION
        # Thresholds calibrated for one model do not carry to another: until recalibrated, nothing goes out as a proposal.
        queue, why = route(cause, p, rec.status, cfg["high"], cfg["low"], calibrated=cfg["model_version"] in (None, version))
        cited = select(cause, ev, rec.book_id)
        bad = evidence.outside(cited, ev)
        if bad or not cited:
            queue = "human"
            why = (f"Rejected: the explanation cited evidence outside what was supplied ({', '.join(bad)})" if bad
                   else "Rejected: the explanation cited no evidence")
            cited = [c for c in cited if c in ev]
        op = narration = None
        was = old.get(rec.book_id)
        kept = not use_model and was and was["cause"] == cause and was["supplied"] == ev
        if kept:
            queue, why, op, narration = was["queue"], was["queue_reason"], was["opinion"], was["narration"]
        if use_model and queue == "second_opinion":
            op = second.opinion(conn, tenant_id, ev, cause, p)
            if op["status"] == "unavailable":
                op = None
                why += ". No strong model is enabled for this tenant, so no second opinion was possible"
            elif op["status"] != "ok":
                queue, why = "human", f"Second opinion rejected: {op['why']}"
                stats["invented_citations"] += bool(op.get("invented"))
            elif op["cause"] == cause:
                queue, why = "proposal", f"Second opinion by the {op['slot']} model agrees ({op['model_version']}). {why}"
            else:
                queue, why = "human", f"Second opinion disagrees: the {op['slot']} model says {op['cause']}, the first pass said {cause}"
            if op:
                op["agrees"] = op.get("cause") == cause
        if use_model and queue != "human":
            narration = second.narrate(conn, tenant_id, cause, ev, actions.ACTIONS[cause])
            if narration:
                stats["narrations" if narration["status"] == "ok" else "rejected_narrations"] += 1
                if narration["status"] != "ok":
                    stats["invented_citations"] += "nvented" in narration["why"]
                    narration = {**narration}
        by_queue[queue] += 1
        conn.execute(
            "insert into explanation (tenant_id, period, book_id, cause, p, route, model, queue, queue_reason, evidence, supplied, action,"
            " high, low, provisional, opinion, narration) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (tenant_id, period, rec.book_id, cause, p, "local", local.NAME, queue, why,
             Jsonb(cited), Jsonb(ev), action, cfg["high"], cfg["low"], cfg["provisional"],
             Jsonb(op) if op else None, Jsonb(narration) if narration and narration.get("status") == "ok" else None))
    return {"by_queue": by_queue, "kept_decided": len(decided), **stats}
