import calendar
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException

from ..audit import audit
from ..auth import User, current_user, require
from ..db import connect
from ..eligibility import scope
from ..owner import summary
from ..policy import check as policy
from ..reports import STUCK
from ..rules.table import lookup
from . import ageing, carry, guard

router = APIRouter()
SECTION, THRESHOLD = "section_16_4_deadline", "claim_comparison_threshold"
NOTE = "Compares everything in the books with the portal's copy, the way the portal does, so blocked or restricted credit is still in these figures. Amounts are rule arithmetic, not model output."


def _month(conn, user: User, month_id: int):
    row = conn.execute("select id, period from month where id = %s and tenant_id = %s", (month_id, user.tenant_id)).fetchone()
    if not row:
        raise HTTPException(404, "No such month")
    y, m = int(row["period"][:4]), int(row["period"][5:7])
    return row["period"], date(y, m, calendar.monthrange(y, m)[1])


def _rule(r) -> dict:
    return {"key": r.key, "state": r.state, "reason": r.reason, "value": r.value if r.usable else None}


@router.get("/api/months/{month_id}/guard")
def get_guard(month_id: int, user: User = Depends(current_user)):
    with connect() as conn:
        period, as_of = _month(conn, user, month_id)
        g = guard.from_db(conn, user.tenant_id, period)
        rule = lookup(conn, THRESHOLD, as_of, user.tenant_id)
        own = policy.current(conn, user.tenant_id)[1].get("claim_threshold_rupees")
    flag = guard.threshold_flag(rule, g["excess"], g["supported"])
    return {**g, "period": period, "as_of": as_of.isoformat(), "threshold_rule": _rule(rule), "flag": flag, "own_level": own, "own_flag": None if own is None else Decimal(g["excess"]) > Decimal(str(own)), "note": NOTE,
            "flag_note": "The level that triggers a flag comes from a verified rule-table value; until a CA verifies it no flag is shown." if flag is None else ""}


@router.get("/api/months/{month_id}/leakage")
def get_leakage(month_id: int, user: User = Depends(current_user)):
    """The same figures as the home page, with the credit that is stuck but can still be claimed set out by age, as of today."""
    with connect() as conn:
        period, month_end = _month(conn, user, month_id)
        scope.require_regular(conn, user.tenant_id)
        status = conn.execute("select status from month where id = %s", (month_id,)).fetchone()["status"]
        s = summary(conn, user.tenant_id, period, status == "approved", most=None)
        as_of = max(month_end, date.today())
        rule = lookup(conn, SECTION, as_of, user.tenant_id)
    risk = [ageing.AtRisk(i["book_id"], date.fromisoformat(i["invoice_date"]), Decimal(i["amount"])) for k in STUCK for i in s["buckets"][k]["items"]]
    return {**ageing.build(risk, as_of, rule), "period": period, "safe": s["safe"] if s["compared"] else None,
            "outside": {k: {"amount": b["amount"], "count": b["count"], "stuck": k in STUCK} for k, b in s["buckets"].items()}}


@router.post("/api/months/{month_id}/carry-forward")
def roll(month_id: int, user: User = Depends(require("executive", "approver"))):
    with connect() as conn:
        period, _ = _month(conn, user, month_id)
        out = carry.roll(conn, user.tenant_id, period)
        audit(conn, user, "carry_forward.roll", "month", month_id, None, out)
    return out


@router.get("/api/carry-forward")
def get_carry(user: User = Depends(current_user)):
    with connect() as conn:
        rows = conn.execute(
            "select c.book_id, b.invoice_no, b.invoice_date, c.origin_period, c.last_period, c.amount::text as amount from carry_item c join book_record b on b.id = c.book_id"
            " where c.tenant_id = %s and c.state = 'open' order by c.origin_period, c.book_id", (user.tenant_id,)).fetchall()
        resolved = conn.execute("select count(*)::int as n from carry_item where tenant_id = %s and state = 'resolved'", (user.tenant_id,)).fetchone()["n"]
        as_of = date.today()
        rule = lookup(conn, SECTION, as_of, user.tenant_id)
    out = []
    for r in rows:
        dl = ageing.deadline_for(r["invoice_date"], rule.value) if rule.usable and ageing._usable(rule.value) else None
        out.append({"book_id": r["book_id"], "invoice_no": r["invoice_no"], "invoice_date": r["invoice_date"].isoformat(), "origin_period": r["origin_period"],
                    "last_period": r["last_period"], "months_carried": carry.months_carried(r["origin_period"], r["last_period"]), "amount": f"{float(r['amount']):.2f}",
                    "deadline": dl.isoformat() if dl else None, "days_left": (dl - as_of).days if dl else None})
    return {"items": out, "resolved": resolved, "as_of": as_of.isoformat(), "deadline_rule": _rule(rule)}
