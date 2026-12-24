"""What to watch while the system runs: model calls against the company's daily limit, queue sizes, and whether the routing cut-offs still fit the model.
The alert levels below are this monitor's defaults for when to look, not law and not tuned."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .audit import audit
from .auth import User, require
from .db import connect
from .baseline.local import VERSION as MODEL
from .rules.table import MINE

router = APIRouter()
NEAR_CAP = 0.8
ERROR_SHARE = 0.2
MIN_CALLS = 10
STALE_DAYS = 30
QUEUE_ALERT = 100


class Caps(BaseModel):
    daily_slot_calls: int | None = Field(default=None, ge=0, le=10000000)


@router.put("/api/ops/caps")
def put_caps(body: Caps, user: User = Depends(require("approver", "ca"))):
    with connect() as conn:
        before = conn.execute("select daily_slot_calls from ops_setting where tenant_id = %s", (user.tenant_id,)).fetchone()
        conn.execute("insert into ops_setting (tenant_id, daily_slot_calls, updated_by) values (%s,%s,%s)"
                     " on conflict (tenant_id) do update set daily_slot_calls = excluded.daily_slot_calls, updated_by = excluded.updated_by, updated_at = now()",
                     (user.tenant_id, body.daily_slot_calls, user.email))
        audit(conn, user, "ops.caps", "tenant", user.tenant_id, before, body.model_dump())
    return body


def queues(conn, tenant_id: int) -> dict:
    n = lambda sql: conn.execute(sql, (tenant_id,)).fetchone()["n"]
    return {
        "intake_rows_to_review": n("select count(*)::int as n from intake_row where tenant_id = %s and state = 'review'"),
        "match_proposals_pending": n("select count(*)::int as n from match_proposal where tenant_id = %s and state = 'pending'"),
        "chase_messages_awaiting_approval": n("select count(*)::int as n from chase_message where tenant_id = %s and state in ('draft', 'edited')"),
        "notice_replies_not_ready": n("select count(*)::int as n from reply_draft where tenant_id = %s and state = 'draft'"),
        "notices_due_within_3_days": n("select count(*)::int as n from notice where tenant_id = %s and deadline is not null and deadline <= current_date + 3"),
    }


def calibration(conn) -> dict:
    r = conn.execute("select high::float as high, low::float as low, provisional, model_version, calibrated_at from router_threshold where head = 'cause'").fetchone()
    if not r:
        return {"state": "Could not check", "why": "No routing cut-offs are stored"}
    age = (datetime.now(timezone.utc) - r["calibrated_at"]).days if r["calibrated_at"] else None
    return {"provisional": r["provisional"], "fitted_for": r["model_version"], "current_model": MODEL, "same_model": r["model_version"] == MODEL,
            "days_since_calibrated": age, "high": r["high"], "low": r["low"]}


@router.get("/api/ops/status")
def status(user: User = Depends(require("approver", "ca"))):
    with connect() as conn:
        t = user.tenant_id
        cap = conn.execute("select daily_slot_calls as calls from ops_setting where tenant_id = %s", (t,)).fetchone() or {"calls": None}
        slots = {r["slot"]: {"calls": r["calls"], "errors": r["errors"], "tokens_in": r["tin"], "tokens_out": r["tout"]} for r in conn.execute(
            "select slot, count(*)::int as calls, count(*) filter (where not ok)::int as errors, coalesce(sum(tokens_in), 0)::int as tin, coalesce(sum(tokens_out), 0)::int as tout"
            " from slot_call where tenant_id = %s and created_at >= now() - interval '24 hours' group by slot", (t,)).fetchall()}
        calls_today = conn.execute("select count(*)::int as n from slot_call where tenant_id = %s and created_at >= date_trunc('day', now())", (t,)).fetchone()["n"]
        q = queues(conn, t)
        cal = calibration(conn)
        unverified = conn.execute("select count(*)::int as n from rule r where state <> 'Verified' and retired_at is null and " + MINE, {"t": user.tenant_id}).fetchone()["n"]
    alerts = []
    if cap["calls"] is not None and calls_today >= cap["calls"] * NEAR_CAP:
        alerts.append(f"Model calls today are {calls_today} of the {cap['calls']} limit" + ("; the limit is reached and the slots refuse new calls" if calls_today >= cap["calls"] else ""))
    for s, v in slots.items():
        if v["calls"] >= MIN_CALLS and v["errors"] / v["calls"] > ERROR_SHARE:
            alerts.append(f"The {s} model failed {v['errors']} of {v['calls']} calls in 24 hours")
    for k, v in q.items():
        if v >= QUEUE_ALERT:
            alerts.append(f"{k.replace('_', ' ')} is {v}")
    if q["notices_due_within_3_days"]:
        alerts.append(f"{q['notices_due_within_3_days']} notice(s) have a reply deadline within 3 days")
    if cal.get("provisional"):
        alerts.append("The routing cut-offs are still provisional; run calibration")
    elif cal.get("same_model") is False:
        alerts.append(f"The cut-offs were fitted for {cal['fitted_for']} but the model is now {cal['current_model']}; recalibrate")
    elif (cal.get("days_since_calibrated") or 0) > STALE_DAYS:
        alerts.append(f"The cut-offs are {cal['days_since_calibrated']} days old")
    return {"as_of": datetime.now(timezone.utc).isoformat(), "windows": "Model calls: last 24 hours. Call limit: the current UTC day.",
            "limits": {"daily_slot_calls": cap["calls"]},
            "slot_calls_today": calls_today, "slots_24h": slots, "queues": q, "rules_not_verified": unverified, "calibration": cal, "alerts": alerts,
            "alert_levels": {"near_limit": NEAR_CAP, "error_share": ERROR_SHARE, "min_calls": MIN_CALLS, "stale_days": STALE_DAYS, "queue_size": QUEUE_ALERT, "note": "Defaults for when to look, not tuned"}}
