from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..audit import audit
from ..auth import User, current_user, require
from ..db import connect
from .table import MINE, own

router = APIRouter()

LIST = """
select r.id, r.key, r.description, r.value, r.state, r.state_reason as reason, r.check_by, r.effective_from, r.effective_to,
       r.source_url, r.source_note, u.email as verified_by, r.verified_at, r.verified_source
from rule r left join app_user u on u.id = r.verified_by
where r.retired_at is null and {mine} {extra} order by r.key
"""


@router.get("/api/rules")
def rules(user: User = Depends(current_user)):
    with connect() as conn:
        return conn.execute(LIST.format(mine=MINE, extra=""), {"t": user.tenant_id}).fetchall()


@router.get("/api/verification-queue")
def queue(user: User = Depends(current_user)):
    """Everything that is not Verified, with why, who must check, and where to look."""
    with connect() as conn:
        return conn.execute(LIST.format(mine=MINE, extra="and r.state <> 'Verified'"), {"t": user.tenant_id}).fetchall()


class Resolve(BaseModel):
    outcome: Literal["confirmed", "rejected", "revised"]
    source_checked: str | None = None
    new_value: Any = None
    note: str | None = None


@router.post("/api/rules/{rule_id}/resolve")
def resolve(rule_id: int, body: Resolve, user: User = Depends(require("ca"))):
    """The only way a row becomes Verified, for this CA's own company. Confirm and revise need the source the CA checked; reject retires the row."""
    source = (body.source_checked or "").strip()
    if body.outcome != "rejected" and not source:
        raise HTTPException(422, "Name the source you checked")
    if body.outcome == "revised" and "new_value" not in body.model_fields_set:
        raise HTTPException(422, "A revision needs the new value")
    with connect() as conn:
        asked = conn.execute("select key, effective_from from rule where id = %s and (tenant_id is null or tenant_id = %s)", (rule_id, user.tenant_id)).fetchone()
        if not asked:
            raise HTTPException(404, "No such rule")
        own(conn, user.tenant_id, asked["key"])
        row = conn.execute("select * from rule where tenant_id = %s and key = %s and effective_from = %s and retired_at is null for update", (user.tenant_id, asked["key"], asked["effective_from"])).fetchone()
        if not row:
            raise HTTPException(404, "No such rule")
        rule_id = row["id"]
        if row["state"] == "Verified":
            raise HTTPException(409, "Already verified")
        if body.outcome == "confirmed" and row["value"] is None:
            raise HTTPException(422, "This row has no value to confirm. Use Revised and supply the value")
        new_value = body.new_value if body.outcome == "revised" else row["value"]
        if body.outcome == "rejected":
            conn.execute("update rule set retired_at = now() where id = %s", (rule_id,))
            after = {"retired": True}
        else:
            conn.execute(
                "update rule set state = 'Verified', state_reason = '', value = %s, verified_by = %s, verified_at = now(), verified_source = %s where id = %s",
                (Jsonb(new_value), user.id, source, rule_id))
            after = {"state": "Verified", "value": new_value, "source": source}
        conn.execute(
            "insert into rule_event (rule_id, outcome, by_user, source_checked, note, old_value, new_value) values (%s, %s, %s, %s, %s, %s, %s)",
            (rule_id, body.outcome, user.id, source or None, body.note, Jsonb(row["value"]), Jsonb(new_value)))
        audit(conn, user, f"rule.{body.outcome}", "rule", rule_id, {"state": row["state"], "value": row["value"]}, after)
    return {"id": rule_id, **after}


class Copy(BaseModel):
    companies: list[int] = Field(min_length=1, max_length=200)


@router.post("/api/rules/{rule_id}/copy")
def copy(rule_id: int, body: Copy, user: User = Depends(require("ca"))):
    """A CA's checked value, applied to other companies where they are the CA, one company at a time as ticked. Each keeps its own copy and record."""
    out = []
    with connect() as conn:
        row = conn.execute("select * from rule where id = %s and tenant_id = %s and state = 'Verified' and retired_at is null", (rule_id, user.tenant_id)).fetchone()
        if not row:
            raise HTTPException(409, "Check this rule here first; only a checked value can be applied to other companies")
        for tid in dict.fromkeys(body.companies):
            if tid == user.tenant_id or not conn.execute("select 1 from team_member where user_id = %s and tenant_id = %s and role = 'ca'", (user.id, tid)).fetchone():
                out.append({"company": tid, "done": False, "why": "You are not the CA of this company"})
                continue
            own(conn, tid, row["key"])
            there = conn.execute("select * from rule where tenant_id = %s and key = %s and effective_from = %s and retired_at is null for update", (tid, row["key"], row["effective_from"])).fetchone()
            if not there:
                out.append({"company": tid, "done": False, "why": "This rule does not apply there for the same dates"})
                continue
            if there["state"] == "Verified" and there["value"] == row["value"]:
                out.append({"company": tid, "done": False, "why": "Already checked with the same value"})
                continue
            conn.execute("update rule set state = 'Verified', state_reason = '', value = %s, verified_by = %s, verified_at = now(), verified_source = %s where id = %s",
                         (Jsonb(row["value"]), user.id, row["verified_source"], there["id"]))
            conn.execute("insert into rule_event (rule_id, outcome, by_user, source_checked, note, old_value, new_value) values (%s, 'confirmed', %s, %s, %s, %s, %s)",
                         (there["id"], user.id, row["verified_source"], f"applied from {conn.execute('select name from tenant where id = %s', (user.tenant_id,)).fetchone()['name']}", Jsonb(there["value"]), Jsonb(row["value"])))
            audit(conn, User(user.id, tid, user.email, "ca"), "rule.copied", "rule", there["id"], {"state": there["state"], "value": there["value"]}, {"state": "Verified", "value": row["value"], "source": row["verified_source"]})
            out.append({"company": tid, "done": True})
    return out


@router.get("/api/rules/{rule_id}/history")
def history(rule_id: int, user: User = Depends(current_user)):
    with connect() as conn:
        return conn.execute(
            "select e.outcome, u.email as by, e.at, e.source_checked, e.note, e.old_value, e.new_value"
            " from rule_event e join app_user u on u.id = e.by_user join rule r on r.id = e.rule_id"
            " where r.tenant_id = %s and r.key = (select key from rule where id = %s and (tenant_id is null or tenant_id = %s)) order by e.id desc", (user.tenant_id, rule_id, user.tenant_id)).fetchall()
