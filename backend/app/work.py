"""Working through the bills that differ: settle them, hand them to someone, set a date, leave a comment, and see what earlier months left over.

A settled bill stops counting as open. "carry" keeps it on the next months' lists, "accept" takes the lower of the two amounts, "not_claiming"
gives the credit up, and "not_ours" says a supplier's bill is not this company's.
"""
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .audit import audit
from .auth import User, current_user, require
from .db import connect
from .match.api import OVER, _month, _within_limit

router = APIRouter()
MAY = {  # what can be said about a bill, by its side and status
    "carry": {("book", "only_in_books"), ("book", "mismatched"), ("portal", "only_on_portal")},
    "accept": {("book", "mismatched"), ("book", "mismatch_in_period"), ("portal", "mismatch_in_period")},
    "not_claiming": {("book", "only_in_books"), ("book", "mismatched"), ("book", "mismatch_in_period")},
    "not_ours": {("portal", "only_on_portal")},
}


class Bill(BaseModel):
    side: Literal["book", "portal"]
    id: int


class Settle(BaseModel):
    items: list[Bill] = Field(min_length=1, max_length=1000)
    resolution: Literal["carry", "accept", "not_claiming", "not_ours", "reopen"]
    note: str = Field("", max_length=1000)


def _state(conn, user: User, side: str, record_id: int) -> dict:
    r = conn.execute("select b.*, m.status = 'approved' as signed from bill_state b left join month m on m.tenant_id = b.tenant_id and m.period = b.period"
                     " where b.tenant_id = %s and b.side = %s and b.record_id = %s", (user.tenant_id, side, record_id)).fetchone()
    if not r:
        raise HTTPException(404, "No such bill. The list may have changed: open it again")
    return r


@router.post("/api/work/settle")
def settle(body: Settle, user: User = Depends(require("executive", "approver"))):
    """All or nothing. A signed-off month's figure never moves: there, only bills left out of it can still be settled."""
    note = body.note.strip()
    if body.resolution in ("not_claiming", "not_ours") and not note:
        raise HTTPException(422, "Say why in a few words, so the CA can follow it later")
    with connect() as conn:
        for it in body.items:
            r = _state(conn, user, it.side, it.id)
            if body.resolution != "reopen" and ((r["side"], r["status"]) not in MAY[body.resolution] or (r["duplicate"] and body.resolution != "not_ours")):
                raise HTTPException(409, "This does not fit one of the chosen bills. " + ("Remove the extra copy of a bill entered twice" if r["duplicate"] else "Choose bills of the same kind and try again"))
            if r["doc_type"] == "credit_note" and body.resolution == "not_claiming":
                raise HTTPException(409, "A credit note lowers your claim, so it cannot be left out. If it was entered by mistake, remove it")
            if r["signed"] and (r["resolution"] == "not_claiming" or body.resolution == "not_claiming" and r["status"] != "only_in_books"):
                raise HTTPException(409, "This month is signed off. Reopen it to change this bill")
            if not _within_limit(conn, user, r["taxable"] + r["tax"]):
                raise HTTPException(403, OVER)
            new = None if body.resolution == "reopen" else body.resolution
            conn.execute("insert into work_item (tenant_id, side, record_id, resolution, basis, note, resolved_by, resolved_at) values (%(t)s, %(s)s, %(i)s, %(r)s, %(b)s, %(n)s, %(u)s, now())"
                         " on conflict (side, record_id) do update set resolution = excluded.resolution, basis = excluded.basis, note = excluded.note, resolved_by = excluded.resolved_by, resolved_at = excluded.resolved_at",
                         {"t": user.tenant_id, "s": it.side, "i": it.id, "r": new, "b": new and r["basis"], "n": note or None, "u": user.id})
            audit(conn, user, "work.settle", "bill", f"{it.side}:{it.id}", {"resolution": r["resolution"] if r["settled"] else None}, {"resolution": new, "note": note or None, "status": r["status"]})
    return {"settled": len(body.items)}


class Assign(BaseModel):
    assignee: int | None = None
    due_on: date | None = None
    comment: str = Field("", max_length=2000)


@router.put("/api/work/{side}/{record_id}")
def assign(side: Literal["book", "portal"], record_id: int, body: Assign, user: User = Depends(current_user)):
    """Everyone in the company can hand a bill to someone, set a date and comment. Deciding about it is a separate step."""
    with connect() as conn:
        r = _state(conn, user, side, record_id)
        if body.assignee and not conn.execute("select 1 from team_member where tenant_id = %s and user_id = %s", (user.tenant_id, body.assignee)).fetchone():
            raise HTTPException(422, "Choose someone in your team")
        if (r["assignee"], r["due_on"]) != (body.assignee, body.due_on):
            conn.execute("insert into work_item (tenant_id, side, record_id, assignee, due_on) values (%s, %s, %s, %s, %s)"
                         " on conflict (side, record_id) do update set assignee = excluded.assignee, due_on = excluded.due_on", (user.tenant_id, side, record_id, body.assignee, body.due_on))
            audit(conn, user, "work.assign", "bill", f"{side}:{record_id}", {"assignee": r["assignee"], "due_on": str(r["due_on"] or "")}, {"assignee": body.assignee, "due_on": str(body.due_on or "")})
        if body.comment.strip():
            conn.execute("insert into work_comment (tenant_id, side, record_id, body, by_user) values (%s, %s, %s, %s, %s)", (user.tenant_id, side, record_id, body.comment.strip(), user.id))
    return {"saved": True}


LIST = """
select b.side, b.record_id as id, b.period, m.id as month_id, b.status, b.resolution, b.note, b.due_on::text as due_on, a.email as assignee_email, b.tax::text as tax,
       case when b.status = 'mismatched' then greatest(k.igst - q.igst, 0) + greatest(k.cgst - q.cgst, 0) + greatest(k.sgst - q.sgst, 0) else b.tax end::text as waiting,
       coalesce(k.supplier_name, p.supplier_name) as supplier_name, coalesce(k.supplier_gstin, p.supplier_gstin) as gstin, coalesce(k.invoice_no, p.invoice_no) as invoice_no,
       coalesce(k.invoice_date, p.invoice_date)::text as invoice_date
from bill_state b join month m on m.tenant_id = b.tenant_id and m.period = b.period
left join book_record k on b.side = 'book' and k.id = b.record_id left join portal_record p on b.side = 'portal' and p.id = b.record_id
left join portal_record q on b.side = 'book' and q.id = b.partner_id
left join app_user a on a.id = b.assignee
where b.tenant_id = %(t)s and not b.rcm and (b.side = 'book' or b.status = 'only_on_portal')
"""


@router.get("/api/work/mine")
def mine(user: User = Depends(current_user)):
    """What this person was asked to look at and is not finished, soonest date first."""
    with connect() as conn:
        rows = conn.execute(LIST + " and b.assignee = %(u)s and (b.needs_work or (b.settled and b.resolution = 'carry')) order by b.due_on nulls last, b.tax desc limit 200", {"t": user.tenant_id, "u": user.id}).fetchall()
    return [{**r, "late": bool(r["due_on"]) and r["due_on"] < date.today().isoformat()} for r in rows]


def carried(conn, tenant_id: int, period: str) -> list[dict]:
    """Bills earlier months left over: carried on purpose, or still open when their month was signed off. One drops off by itself once the supplier reports it.
    A credit note has already come off its own month's claim, so it is not waiting for anything."""
    return conn.execute(LIST + " and b.doc_type <> 'credit_note' and b.period < %(p)s and ((b.settled and b.resolution = 'carry') or (b.needs_work and m.status = 'approved')) order by b.period, b.tax desc limit 1000", {"t": tenant_id, "p": period}).fetchall()


@router.get("/api/months/{month_id}/carried")
def get_carried(month_id: int, user: User = Depends(current_user)):
    with connect() as conn:
        rows = carried(conn, user.tenant_id, _month(conn, user, month_id)["period"])
    return {"items": rows, "tax": f"{sum((Decimal(r['waiting']) for r in rows if r['side'] == 'book'), Decimal(0)):.2f}"}
