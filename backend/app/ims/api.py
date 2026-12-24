import calendar
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..audit import audit
from ..auth import User, current_user, require
from ..db import connect
from ..policy import check as policy
from ..rules.table import lookup
from .recommend import recommend

router = APIRouter()
CUTOFF, CREDIT = "ims_cutoff_day", "ims_credit_note_pending"
NOTE = "A record of decisions only. Nothing is sent to the portal: the Approver's decision here must still be made on the portal by a person."

ITEMS = """
select p.id as portal_id, p.invoice_no, p.supplier_name, p.supplier_gstin, p.invoice_date::text as invoice_date, p.doc_type,
       (p.igst + p.cgst + p.sgst)::text as tax, p.itc_available, s.status, s.duplicate, s.features,
       exists (select 1 from match_proposal m where m.tenant_id = p.tenant_id and m.portal_id = p.id and m.state = 'pending') as has_proposal,
       (select e.cause from explanation e where e.tenant_id = p.tenant_id and e.book_id = s.partner_id limit 1) as cause,
       d.decision, d.note, d.decided_role, d.decided_at, u.email as decided_by
from portal_record p
join match_status s on s.side = 'portal' and s.record_id = p.id
left join ims_decision d on d.tenant_id = p.tenant_id and d.portal_id = p.id
left join app_user u on u.id = d.decided_by
where p.tenant_id = %s and p.period = %s {extra} order by p.id
"""


def _month(conn, user: User, month_id: int):
    row = conn.execute("select period from month where id = %s and tenant_id = %s", (month_id, user.tenant_id)).fetchone()
    if not row:
        raise HTTPException(404, "No such month")
    y, m = int(row["period"][:4]), int(row["period"][5:7])
    return row["period"], date(y, m, calendar.monthrange(y, m)[1])


def _items(conn, tenant_id: int, period: str, as_of: date, extra: str = "", args: tuple = ()):
    credit_rule = lookup(conn, CREDIT, as_of, tenant_id)
    pends = policy.current(conn, tenant_id)[1].get("ims_credit_notes_may_stay_pending") is not False
    out = []
    for r in conn.execute(ITEMS.format(extra=extra), (tenant_id, period, *args)).fetchall():
        rec = recommend(r["doc_type"], r["status"], r["itc_available"], r["duplicate"], r["has_proposal"], (r["features"] or {}).get("deltas", {}), r["cause"], credit_rule, pends)
        out.append({"portal_id": r["portal_id"], "invoice_no": r["invoice_no"], "supplier_name": r["supplier_name"], "supplier_gstin": r["supplier_gstin"],
                    "invoice_date": r["invoice_date"], "doc_type": r["doc_type"], "tax": r["tax"], "status": r["status"], **rec,
                    "decision": {"decision": r["decision"], "note": r["note"], "role": r["decided_role"], "by": r["decided_by"], "at": r["decided_at"].isoformat()} if r["decision"] else None})
    return out, credit_rule


def _cutoff(conn, tenant_id: int, period: str, as_of: date) -> dict:
    rule = lookup(conn, CUTOFF, as_of, tenant_id)
    day = rule.value.get("day") if rule.usable and isinstance(rule.value, dict) else None
    y, m = int(period[:4]), int(period[5:7])
    on = lambda d: date(y + (m == 12), m % 12 + 1, d).isoformat() if isinstance(d, int) and 1 <= d <= 28 else None  # noqa: E731
    when = on(day)
    return {"rule": {"key": rule.key, "state": rule.state, "reason": rule.reason, "value": rule.value if rule.usable else None}, "date": when, "planned": on(policy.current(conn, tenant_id)[1].get("ims_cutoff_day"))}


@router.get("/api/months/{month_id}/ims")
def get_ims(month_id: int, user: User = Depends(current_user)):
    with connect() as conn:
        period, as_of = _month(conn, user, month_id)
        items, credit_rule = _items(conn, user.tenant_id, period, as_of)
        cutoff = _cutoff(conn, user.tenant_id, period, as_of)
        bulk_allowed = _bulk_allowed(conn, user.tenant_id)
    touched = lambda i: i["decision"] and not (i["decision"]["decision"] == "pending" and i["cannot_pend"])
    deemed = [i for i in items if not touched(i)]
    return {
        "bulk_allowed": bulk_allowed, "period": period, "note": NOTE, "cutoff": cutoff,
        "credit_note_rule": {"key": credit_rule.key, "state": credit_rule.state, "reason": credit_rule.reason},
        "items": items,
        "summary": {"accept": sum(i["recommendation"] == "accept" for i in items), "pending": sum(i["recommendation"] == "pending" for i in items),
                    "needs_person": sum(i["recommendation"] is None for i in items), "credit_notes": sum(i["credit_note"] for i in items),
                    "accept_verified": sum(i["recommendation"] == "accept" and i["state"] == "Verified" for i in items), "decided": sum(1 for i in items if i["decision"])},
        "deemed": {"count": len(deemed), "amount": f"{sum((Decimal(i['tax']) for i in deemed), Decimal(0)):.2f}",
                   "against_recommendation": sum(i["recommendation"] != "accept" for i in deemed),
                   "note": "Records with no decision here (and credit notes that cannot be kept pending) would be treated as accepted on the cut-off day."},
    }


class Decide(BaseModel):
    decision: Literal["accept", "reject", "pending"]
    note: str | None = None


def _save(conn, user: User, item: dict, decision: str, note: str | None, action: str):
    before = item["decision"]
    conn.execute(
        "insert into ims_decision (tenant_id, portal_id, decision, note, recommendation, decided_by, decided_role, decided_at) values (%s,%s,%s,%s,%s,%s,%s, now())"
        " on conflict (tenant_id, portal_id) do update set decision = excluded.decision, note = excluded.note, recommendation = excluded.recommendation,"
        " decided_by = excluded.decided_by, decided_role = excluded.decided_role, decided_at = now()",
        (user.tenant_id, item["portal_id"], decision, note, item["recommendation"], user.id, user.role))
    audit(conn, user, action, "ims_decision", item["portal_id"], before,
          {"decision": decision, "note": note, "role": user.role, "recommendation": item["recommendation"], "state": item["state"]})


def _one(conn, user: User, portal_id: int):
    row = conn.execute("select period from portal_record where id = %s and tenant_id = %s", (portal_id, user.tenant_id)).fetchone()
    if not row:
        raise HTTPException(404, "No such record")
    y, m = int(row["period"][:4]), int(row["period"][5:7])
    items, _ = _items(conn, user.tenant_id, row["period"], date(y, m, calendar.monthrange(y, m)[1]), "and p.id = %s", (portal_id,))
    return items[0]


@router.post("/api/ims/{portal_id}/decision")
def decide(portal_id: int, body: Decide, user: User = Depends(require("approver"))):
    with connect() as conn:
        item = _one(conn, user, portal_id)
        if body.decision == "pending" and item["cannot_pend"]:
            raise HTTPException(409, "This credit note cannot be kept pending; accept or reject it")
        note = (body.note or "").strip() or None
        if item["recommendation"] is not None and body.decision != item["recommendation"] and not note:
            raise HTTPException(422, "Deciding against the recommendation needs a written reason")
        _save(conn, user, item, body.decision, note, "ims.decide")
    return {"portal_id": portal_id, "decision": body.decision}


def _bulk_allowed(conn, tenant_id: int) -> bool:
    return policy.current(conn, tenant_id)[1].get("ims_handling") != "review_all"


class Bulk(BaseModel):
    portal_ids: list[int]


@router.post("/api/months/{month_id}/ims/bulk-accept")
def bulk_accept(month_id: int, body: Bulk, user: User = Depends(require("approver"))):
    """All or nothing: only Verified accept recommendations may be accepted in bulk."""
    with connect() as conn:
        period, as_of = _month(conn, user, month_id)
        if not _bulk_allowed(conn, user.tenant_id):
            raise HTTPException(409, "Your company's policy is to review every record one at a time")
        items, _ = _items(conn, user.tenant_id, period, as_of)
        by_id = {i["portal_id"]: i for i in items}
        refused = [p for p in body.portal_ids if p not in by_id or by_id[p]["recommendation"] != "accept" or by_id[p]["state"] != "Verified"]
        if refused or not body.portal_ids:
            raise HTTPException(409, {"message": "Bulk accept is only for Verified items that are recommended for acceptance", "refused": refused})
        for p in dict.fromkeys(body.portal_ids):
            _save(conn, user, by_id[p], "accept", None, "ims.bulk_accept")
    return {"accepted": len(set(body.portal_ids))}
