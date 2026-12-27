from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from ..audit import audit
from ..auth import User, current_user, require
from ..db import connect
from ..taxonomy import CLASSES
from . import actions
from .run import explain_month

router = APIRouter()


def _month(conn, user: User, month_id: int) -> dict:
    row = conn.execute("select id, period from month where id = %s and tenant_id = %s", (month_id, user.tenant_id)).fetchone()
    if not row:
        raise HTTPException(404, "No such month")
    return row


@router.post("/api/months/{month_id}/explain")
def run(month_id: int, user: User = Depends(require("executive", "approver"))):
    with connect() as conn:
        month = _month(conn, user, month_id)
        out = explain_month(conn, user.tenant_id, month["period"])
        audit(conn, user, "explain.run", "month", month_id, None, out)
    return out


@router.get("/api/causes")
def causes(user: User = Depends(current_user)):
    return [{"cause": c, "action": a} for c, a in actions.ACTIONS.items()]


@router.get("/api/months/{month_id}/explanations")
def explanations(month_id: int, queue: Literal["proposal", "second_opinion", "human"] | None = None,
                 state: Literal["pending", "accepted", "edited", "rejected"] | None = None, user: User = Depends(current_user)):
    with connect() as conn:
        month = _month(conn, user, month_id)
        rows = conn.execute(
            "select e.id, e.book_id, b.invoice_no, b.invoice_date::text as invoice_date, b.taxable::text as taxable, e.cause, e.p::float as p,"
            " e.route, e.model, e.queue, e.queue_reason, e.evidence, e.supplied, e.action, e.high::float as high, e.low::float as low,"
            " e.provisional, e.opinion, e.narration, e.state, e.final_cause, e.final_action, e.note, u.email as reviewed_by, e.reviewed_at"
            " from explanation e join book_record b on b.id = e.book_id left join app_user u on u.id = e.reviewed_by"
            " where e.tenant_id = %s and e.period = %s and (%s::text is null or e.queue = %s) and (%s::text is null or e.state = %s)"
            " order by e.id", (user.tenant_id, month["period"], queue, queue, state, state)).fetchall()
    return [{**r, "label": CLASSES.get(r["cause"], "The records do not show why.")} for r in rows]


class Decision(BaseModel):
    decision: Literal["accept", "edit", "reject"]
    cause: str | None = None
    action: str | None = None
    note: str | None = None

    @model_validator(mode="after")
    def check(self):
        if self.decision == "edit":
            if not self.cause and not (self.action or "").strip():
                raise ValueError("An edit needs a new cause or new action text")
            if self.cause and self.cause not in {*CLASSES, "UNKNOWN"}:
                raise ValueError("Unknown cause")
        return self


@router.post("/api/explanations/{explanation_id}/decision")
def decide(explanation_id: int, body: Decision, user: User = Depends(require("executive", "approver"))):
    with connect() as conn:
        e = conn.execute("select * from explanation where id = %s and tenant_id = %s for update", (explanation_id, user.tenant_id)).fetchone()
        if not e:
            raise HTTPException(404, "No such explanation")
        if e["state"] != "pending":
            raise HTTPException(409, f"Already {e['state']}")
        state = {"accept": "accepted", "edit": "edited", "reject": "rejected"}[body.decision]
        cause = body.cause or e["cause"] if body.decision == "edit" else e["cause"] if body.decision == "accept" else None
        action = ((body.action or "").strip() or actions.ACTIONS[cause]) if body.decision == "edit" else e["action"] if body.decision == "accept" else None
        conn.execute("update explanation set state = %s, final_cause = %s, final_action = %s, note = %s, reviewed_by = %s, reviewed_at = now() where id = %s",
                     (state, cause, action, body.note, user.id, explanation_id))
        audit(conn, user, f"explanation.{body.decision}", "explanation", explanation_id,
              {"state": "pending", "cause": e["cause"], "action": e["action"]}, {"state": state, "cause": cause, "action": action, "note": body.note})
    return {"id": explanation_id, "state": state}


class Thresholds(BaseModel):
    high: float = Field(ge=0, le=1)
    low: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def order(self):
        if self.low > self.high:
            raise ValueError("low must not exceed high")
        return self


@router.get("/api/router-thresholds")
def get_thresholds(user: User = Depends(current_user)):
    with connect() as conn:
        return conn.execute("select head, high::float as high, low::float as low, provisional from router_threshold order by head").fetchall()


@router.put("/api/router-thresholds/{head}")
def put_thresholds(head: str, body: Thresholds, user: User = Depends(require("approver", "ca"))):
    """Keeps the provisional flag: only calibration (ticket 11) clears it."""
    with connect() as conn:
        before = conn.execute("select high::float as high, low::float as low, provisional from router_threshold where head = %s", (head,)).fetchone()
        if not before:
            raise HTTPException(404, "No such head")
        conn.execute("update router_threshold set high = %s, low = %s, set_by = %s, set_at = now() where head = %s", (body.high, body.low, user.id, head))
        after = {"high": body.high, "low": body.low, "provisional": before["provisional"]}
        audit(conn, user, "router.thresholds", "router_threshold", head, before, after)
    return after
