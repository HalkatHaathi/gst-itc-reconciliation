from collections import Counter
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..audit import audit, month_changed
from ..auto import after_change
from ..auth import User, allowed, current_user, require
from ..db import connect
from ..eligibility import scope
from ..gstin import valid
from .probable import TIERS
from ..policy import check as policy
from .run import load_settings, run_matching, tolerance

router = APIRouter()

BOOK = """
select 'book' as side, s.record_id as id, s.status, s.duplicate, s.features, s.partner_id,
       r.supplier_name, r.supplier_gstin as gstin, r.invoice_no, r.invoice_date::text as invoice_date,
       r.taxable::text as taxable, (r.igst + r.cgst + r.sgst)::text as tax, r.doc_type,
       r.igst::text as igst, r.cgst::text as cgst, r.sgst::text as sgst,
       p.invoice_no as partner_invoice_no, p.taxable::text as partner_taxable, (p.igst + p.cgst + p.sgst)::text as partner_tax, p.period as partner_period
{state}
from bill_state s join book_record r on s.side = 'book' and r.id = s.record_id
left join portal_record p on p.id = s.partner_id
where s.tenant_id = %(t)s and r.period = %(p)s and (s.status = 'reconciled') = %(rec)s
  and not exists (select 1 from rcm_result x where x.book_id = r.id)
"""
PORTAL = """
select 'portal' as side, s.record_id as id, s.status, s.duplicate, s.features, s.partner_id,
       r.supplier_name, r.supplier_gstin as gstin, r.invoice_no, r.invoice_date::text as invoice_date,
       r.taxable::text as taxable, (r.igst + r.cgst + r.sgst)::text as tax, r.doc_type,
       b.invoice_no as partner_invoice_no, b.taxable::text as partner_taxable, (b.igst + b.cgst + b.sgst)::text as partner_tax, b.period as partner_period
{state}
from bill_state s join portal_record r on s.side = 'portal' and r.id = s.record_id
left join book_record b on b.id = s.partner_id
where s.tenant_id = %(t)s and r.period = %(p)s and s.status = 'only_on_portal'
"""
STATE = """, s.settled, s.needs_work, s.resolution, s.note, s.due_on::text as due_on, s.assignee, a.email as assignee_email, rb.email as resolved_by,
       (select coalesce(json_agg(json_build_object('by', u.email, 'at', c.at, 'body', c.body) order by c.id), '[]') from work_comment c join app_user u on u.id = c.by_user
         where c.side = s.side and c.record_id = s.record_id) as comments,
       (select json_build_object('answer', y.answer, 'filed_on', y.filed_on, 'as_filed', y.as_filed, 'note', y.note, 'at', y.at) from supplier_reply y join chase_item c on c.id = y.chase_item_id
         where c.tenant_id = s.tenant_id and c.supplier_gstin = r.supplier_gstin and c.invoices @> jsonb_build_array(jsonb_build_object('invoice_no', r.invoice_no)) order by y.id desc limit 1) as supplier_says"""
PEOPLE = "left join app_user a on a.id = s.assignee left join app_user rb on rb.id = s.resolved_by\nwhere s.tenant_id"
BOOK, PORTAL = (q.replace("{state}", STATE.strip()).replace("where s.tenant_id", PEOPLE) for q in (BOOK, PORTAL))


def _month(conn, user: User, month_id: int) -> dict:
    month = conn.execute("select id, period from month where id = %s and tenant_id = %s", (month_id, user.tenant_id)).fetchone()
    if not month:
        raise HTTPException(404, "No such month")
    return month


def _counts(conn, user: User, period: str) -> dict:
    """Bills by where matching left them; the ones a person has settled are counted under settled instead."""
    out = dict.fromkeys(("reconciled", "mismatched", "only_in_books", "only_on_portal", "mismatch_in_period"), 0)
    settled = 0
    for r in conn.execute("select side, status, settled, count(*)::int as n from bill_state where tenant_id = %s and period = %s and not rcm group by 1, 2, 3", (user.tenant_id, period)).fetchall():
        if r["side"] == "book" or r["status"] == "only_on_portal":
            if r["settled"]:
                settled += r["n"]
            else:
                out[r["status"]] += r["n"]
    return {**out, "settled": settled} if settled else out


def _needs_work(conn, user: User, period: str) -> dict:
    """The bills a person still has to do something about, by status."""
    return {r["status"]: r["n"] for r in conn.execute(
        "select status, count(*)::int as n from bill_state where tenant_id = %s and period = %s and needs_work and not rcm and (side = 'book' or status = 'only_on_portal') group by 1 order by 1", (user.tenant_id, period)).fetchall()}


def open_problems(conn, user: User, period: str) -> dict:
    """What an approver should see before signing off; only the non-zero counts."""
    out = _needs_work(conn, user, period)
    out["pairs_to_review"] = conn.execute(
        "select count(*)::int as n from match_proposal p join book_record b on b.id = p.book_id"
        " where p.tenant_id = %s and b.period = %s and p.state = 'pending'", (user.tenant_id, period)).fetchone()["n"]
    if not conn.execute("select 1 from portal_record where tenant_id = %s and period = %s limit 1", (user.tenant_id, period)).fetchone():
        out["missing_gstr2b"] = 1
    if not any(_counts(conn, user, period).values()):
        out["entries_never_matched"] = conn.execute("select count(*)::int as n from book_record where tenant_id = %s and period = %s", (user.tenant_id, period)).fetchone()["n"]
    return {k: n for k, n in out.items() if n}


@router.get("/api/months/{month_id}/exceptions")
def exceptions(month_id: int, status: str | None = None, side: str | None = None, user: User = Depends(current_user)):
    with connect() as conn:
        month = _month(conn, user, month_id)
        args = {"t": user.tenant_id, "p": month["period"], "rec": status == "reconciled"}
        notes = policy.current(conn, user.tenant_id)[1].get("vendor_handling") or {}
        open_by = _needs_work(conn, user, month["period"])
        items = conn.execute(BOOK, args).fetchall()
        if not args["rec"]:  # a pair is listed once, from the books side
            items += conn.execute(PORTAL, args).fetchall()
        summary = _counts(conn, user, month["period"])
    keep = lambda i: i["settled"] if status == "settled" else (not i["settled"] and (not status or i["status"] == status))  # noqa: E731
    items = [{**i, "vendor_note": notes.get(i["gstin"])} for i in items if keep(i) and (not side or i["side"] == side)]
    items.sort(key=lambda i: (i["status"], i["supplier_name"], i["invoice_no"], i["side"]))
    return {"summary": summary, "open": sum(open_by.values()), "open_by": open_by, "items": items[:1000]}


@router.post("/api/months/{month_id}/match")
def run(month_id: int, user: User = Depends(require("executive", "approver"))):
    with connect() as conn:
        month = _month(conn, user, month_id)
        scope.require_regular(conn, user.tenant_id)
        before = _counts(conn, user, month["period"])
        after = run_matching(conn, user.tenant_id)
        audit(conn, user, "match.run", "month", month_id, before, after)
        after_change(conn, user, month["period"])
    return {"summary": after}


QUEUE = """
select pr.id, pr.state, pr.tier, pr.score::float as score, pr.evidence, rv.email as reviewed_by, pr.reviewed_at,
       b.id as b_id, b.supplier_name, b.supplier_gstin as b_gstin, b.invoice_no as b_no, b.invoice_date::text as b_date,
       b.period as b_period, b.taxable::text as b_taxable, (b.igst + b.cgst + b.sgst)::text as b_tax,
       p.id as p_id, p.supplier_gstin as p_gstin, p.invoice_no as p_no, p.invoice_date::text as p_date,
       p.taxable::text as p_taxable, (p.igst + p.cgst + p.sgst)::text as p_tax
from match_proposal pr
join book_record b on b.id = pr.book_id join portal_record p on p.id = pr.portal_id
left join app_user rv on rv.id = pr.reviewed_by
where pr.tenant_id = %s and b.period = %s
order by pr.score desc, pr.id
"""


def _plain_pairs(rows: list[dict], rounding: Decimal) -> set[int]:
    """Proposals one click may confirm together: the same number once tidied, amounts within rounding, and no other candidate on either side."""
    pending = [r for r in rows if r["state"] == "pending"]
    uses = Counter(("b", r["b_id"]) for r in pending) + Counter(("p", r["p_id"]) for r in pending)
    return {r["id"] for r in pending if r["tier"] == "normalised_number" and uses["b", r["b_id"]] == uses["p", r["p_id"]] == 1
            and all(abs(Decimal(d)) <= rounding for d in r["evidence"]["deltas"].values())}


def _within_limit(conn, user: User, rupees: Decimal) -> bool:
    """Above the company's limit a decision needs an approver (or the owner), not the person who prepares the books."""
    limit = policy.current(conn, user.tenant_id)[1].get("approval_limit_rupees")
    return limit is None or rupees <= Decimal(str(limit)) or allowed(user, "approver")


OVER = "This bill is above the amount your company lets an accounts executive decide. Ask an approver"


def _side(r: dict, k: str) -> dict:
    return {"id": r[f"{k}_id"], "gstin": r[f"{k}_gstin"], "invoice_no": r[f"{k}_no"], "invoice_date": r[f"{k}_date"],
            "taxable": r[f"{k}_taxable"], "tax": r[f"{k}_tax"]}


@router.get("/api/months/{month_id}/review-queue")
def review_queue(month_id: int, state: Literal["pending", "confirmed", "rejected"] | None = None, user: User = Depends(current_user)):
    with connect() as conn:
        month = _month(conn, user, month_id)
        rows = conn.execute(QUEUE, (user.tenant_id, month["period"])).fetchall()
        books = conn.execute("select count(*)::int as n from book_record where tenant_id = %s and period = %s",
                             (user.tenant_id, month["period"])).fetchone()["n"]
        plain = _plain_pairs(rows, tolerance(conn, user.tenant_id))
    counts = {s: sum(1 for r in rows if r["state"] == s) for s in ("pending", "confirmed", "rejected")}
    decided = counts["confirmed"] + counts["rejected"]
    items = [{"id": r["id"], "plain": r["id"] in plain, "state": r["state"], "tier": r["tier"], "score": r["score"], "evidence": r["evidence"],
              "reviewed_by": r["reviewed_by"], "supplier_name": r["supplier_name"],
              "book": _side(r, "b"), "portal": _side(r, "p")}
             for r in rows if not state or r["state"] == state]
    return {
        "counts": counts,
        "metrics": {
            "queue_size_per_1000_invoices": round(counts["pending"] / books * 1000, 1) if books else None,
            # A person "changes" the system's suggestion by rejecting it; confirming agrees with it.
            "human_change_rate": round(counts["rejected"] / decided, 3) if decided else None,
        },
        "items": items,
    }


class Decision(BaseModel):
    decision: Literal["confirm", "reject"]


@router.post("/api/proposals/{proposal_id}/decision")
def decide(proposal_id: int, body: Decision, user: User = Depends(require("executive", "approver"))):
    with connect() as conn:
        pr = conn.execute("select * from match_proposal where id = %s and tenant_id = %s", (proposal_id, user.tenant_id)).fetchone()
        if not pr:
            raise HTTPException(404, "No such proposal")
        if pr["state"] != "pending":
            raise HTTPException(409, f"Already {pr['state']}")
        new = "confirmed" if body.decision == "confirm" else "rejected"
        book = conn.execute("select period, taxable + igst + cgst + sgst as t from book_record where id = %s", (pr["book_id"],)).fetchone()
        if new == "confirmed" and not _within_limit(conn, user, book["t"]):
            raise HTTPException(403, OVER)
        conn.execute("update match_proposal set state = %s, reviewed_by = %s, reviewed_at = now() where id = %s", (new, user.id, proposal_id))
        audit(conn, user, f"match.{body.decision}", "proposal", proposal_id, {"state": "pending"},
              {"state": new, "book_id": pr["book_id"], "portal_id": pr["portal_id"], "tier": pr["tier"]})
        summary = run_matching(conn, user.tenant_id)
        after_change(conn, user, book["period"])
    return {"id": proposal_id, "state": new, "summary": summary}


@router.post("/api/proposals/{proposal_id}/undo")
def undo(proposal_id: int, user: User = Depends(require("executive", "approver"))):
    """Puts a decided pair back to waiting, so it can be confirmed or rejected again."""
    with connect() as conn:
        pr = conn.execute("select * from match_proposal where id = %s and tenant_id = %s for update", (proposal_id, user.tenant_id)).fetchone()
        if not pr:
            raise HTTPException(404, "No such proposal")
        if pr["state"] == "pending":
            raise HTTPException(409, "Nothing to undo: this pair is still waiting for a decision")
        book = conn.execute("select period, taxable + igst + cgst + sgst as t from book_record where id = %s", (pr["book_id"],)).fetchone()
        if conn.execute("select 1 from month m where m.tenant_id = %s and m.status = 'approved' and m.period in (%s, (select period from portal_record where id = %s)) for update",
                        (user.tenant_id, book["period"], pr["portal_id"])).fetchone():
            raise HTTPException(409, "This month is signed off. Reopen it to change this pair")
        if pr["state"] == "confirmed" and not _within_limit(conn, user, book["t"]):
            raise HTTPException(403, OVER)
        conn.execute("update match_proposal set state = 'pending', reviewed_by = null, reviewed_at = null where id = %s", (proposal_id,))
        audit(conn, user, "match.undo", "proposal", proposal_id, {"state": pr["state"]}, {"state": "pending", "book_id": pr["book_id"], "portal_id": pr["portal_id"]})
        summary = run_matching(conn, user.tenant_id)
        after_change(conn, user, book["period"])
    return {"id": proposal_id, "state": "pending", "summary": summary}


class BulkConfirm(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=2000)


@router.post("/api/months/{month_id}/proposals/confirm")
def confirm_many(month_id: int, body: BulkConfirm, user: User = Depends(require("executive", "approver"))):
    """All or nothing, and only for the plain ones: anything with a doubt is decided one at a time."""
    with connect() as conn:
        month = _month(conn, user, month_id)
        rows = {r["id"]: r for r in conn.execute(QUEUE, (user.tenant_id, month["period"])).fetchall()}
        if not set(body.ids) <= _plain_pairs(list(rows.values()), tolerance(conn, user.tenant_id)):
            raise HTTPException(409, "Some of these pairs changed or need a closer look. Open the page again and decide those one at a time")
        ids = [i for i in dict.fromkeys(body.ids) if _within_limit(conn, user, Decimal(rows[i]["b_taxable"]) + Decimal(rows[i]["b_tax"]))]
        conn.execute("update match_proposal set state = 'confirmed', reviewed_by = %s, reviewed_at = now() where id = any(%s)", (user.id, ids))
        for i in ids:
            audit(conn, user, "match.confirm", "proposal", i, {"state": "pending"}, {"state": "confirmed", "together_with": len(ids), "book_id": rows[i]["b_id"], "portal_id": rows[i]["p_id"]})
        run_matching(conn, user.tenant_id)
        after_change(conn, user, month["period"])
    return {"confirmed": len(ids), "above_limit": len(set(body.ids)) - len(ids)}


class SettingsBody(BaseModel):
    value_abs: Decimal = Field(ge=0, le=1000)
    value_pct: Decimal = Field(ge=0, le=Decimal("0.1"))
    date_days: int = Field(ge=0, le=31)
    tiers: list[Literal["normalised_number", "value_date", "gstin_fix"]]


def _settings_dict(conn, tenant_id: int) -> dict:
    s = load_settings(conn, tenant_id)
    return {"value_abs": str(s.value_abs), "value_pct": str(s.value_pct), "date_days": s.date_days, "tiers": list(s.tiers)}


@router.get("/api/match-settings")
def get_settings(user: User = Depends(current_user)):
    with connect() as conn:
        return {**_settings_dict(conn, user.tenant_id), "available_tiers": list(TIERS)}


@router.put("/api/match-settings")
def put_settings(body: SettingsBody, user: User = Depends(require("approver", "ca"))):
    """Saved settings apply from the next matching run."""
    with connect() as conn:
        before = _settings_dict(conn, user.tenant_id)
        conn.execute(
            "update match_settings set value_abs = %s, value_pct = %s, date_days = %s, tiers = %s where tenant_id = %s",
            (body.value_abs, body.value_pct, body.date_days, Jsonb(body.tiers), user.tenant_id),
        )
        after = _settings_dict(conn, user.tenant_id)
        audit(conn, user, "match.settings", "match_settings", user.tenant_id, before, after)
    return after


class BookFix(BaseModel):
    supplier_gstin: str = Field(max_length=15)
    invoice_no: str = Field(min_length=1, max_length=100)
    taxable: Decimal = Field(max_digits=14, decimal_places=2)
    igst: Decimal = Field(max_digits=14, decimal_places=2)
    cgst: Decimal = Field(max_digits=14, decimal_places=2)
    sgst: Decimal = Field(max_digits=14, decimal_places=2)
    doc_type: Literal["invoice", "credit_note", "debit_note"] | None = None  # None leaves it as it is


def _open_book(conn, user: User, book_id: int) -> dict:
    """The entry, locked, with its month still open to change."""
    r = conn.execute("select * from book_record where id = %s and tenant_id = %s for update", (book_id, user.tenant_id)).fetchone()
    if not r:
        raise HTTPException(404, "No such entry")
    m = conn.execute("select status from month where tenant_id = %s and period = %s for update", (user.tenant_id, r["period"])).fetchone()  # locked against a sign-off in progress
    if m and m["status"] == "approved":
        raise HTTPException(409, "This month is approved, so its books cannot change")
    return r


def _plain(r: dict) -> dict:
    return {k: v if v is None or isinstance(v, (int, str)) else str(v) for k, v in r.items()}


@router.patch("/api/books/{book_id}")
def fix_book(book_id: int, body: BookFix, user: User = Depends(require("executive", "approver"))):
    g = body.supplier_gstin.strip().upper()
    with connect() as conn:
        scope.require_regular(conn, user.tenant_id)
        before = _open_book(conn, user, book_id)
        if g and g != before["supplier_gstin"] and not valid(g):  # an unchanged "UNREGISTERED" stays
            raise HTTPException(422, "That GSTIN fails its check digit")
        # move the total by what changed, so round-off or cess inside it survives
        total = before["total"] + sum(getattr(body, f) - before[f] for f in ("taxable", "igst", "cgst", "sgst"))
        conn.execute("update book_record set supplier_gstin = %s, invoice_no = %s, taxable = %s, igst = %s, cgst = %s, sgst = %s, total = %s, doc_type = coalesce(%s, doc_type) where id = %s",
                     (g, body.invoice_no.strip(), body.taxable, body.igst, body.cgst, body.sgst, total, body.doc_type, book_id))
        month_changed(conn, user, before["period"])
        audit(conn, user, "book.fix", "book_record", book_id, _plain(before), body.model_dump(mode="json"))
        run_matching(conn, user.tenant_id)
        after_change(conn, user, before["period"])
    return {"id": book_id}


@router.delete("/api/books/{book_id}")
def remove_book(book_id: int, user: User = Depends(require("executive", "approver"))):
    with connect() as conn:
        scope.require_regular(conn, user.tenant_id)
        before = _open_book(conn, user, book_id)
        if conn.execute("select 1 from payment where book_id = %s union all select 1 from exhibit where book_id = %s", (book_id, book_id)).fetchone():
            raise HTTPException(409, "A payment or a piece of evidence is linked to this entry, so it cannot be removed")
        for table in ("match_proposal", "explanation", "carry_item"):
            conn.execute(f"delete from {table} where book_id = %s", (book_id,))
        for table in ("work_item", "work_comment"):
            conn.execute(f"delete from {table} where side = 'book' and record_id = %s", (book_id,))
        month_changed(conn, user, before["period"])
        conn.execute("update bank_line set suggested_book_id = null where suggested_book_id = %s", (book_id,))
        conn.execute("delete from book_record where id = %s", (book_id,))
        conn.execute("update month set invoice_count = (select count(*) from book_record where tenant_id = %s and period = %s) where tenant_id = %s and period = %s",
                     (user.tenant_id, before["period"], user.tenant_id, before["period"]))
        audit(conn, user, "book.remove", "book_record", book_id, _plain(before), None)  # the whole row, so it can be put back
        run_matching(conn, user.tenant_id)
        after_change(conn, user, before["period"])
    return {"removed": book_id}
