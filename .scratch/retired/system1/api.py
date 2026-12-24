from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ..audit import audit
from ..auth import User, current_user, require
from ..db import connect
from .client import MODEL, NOTICE

router = APIRouter()


def _state(conn, tenant_id: int) -> dict:
    row = conn.execute("select system1_enabled from tenant where id = %s", (tenant_id,)).fetchone()
    return {"enabled": row["system1_enabled"], "model": MODEL, "notice": NOTICE}


@router.get("/api/system1")
def get_system1(user: User = Depends(current_user)):
    with connect() as conn:
        return _state(conn, user.tenant_id)


class Switch(BaseModel):
    enabled: bool


@router.put("/api/system1")
def put_system1(body: Switch, user: User = Depends(require("approver", "ca"))):
    with connect() as conn:
        before = _state(conn, user.tenant_id)["enabled"]
        conn.execute("update tenant set system1_enabled = %s where id = %s", (body.enabled, user.tenant_id))
        audit(conn, user, "system1.switch", "system1", user.tenant_id, {"enabled": before}, {"enabled": body.enabled})
        return _state(conn, user.tenant_id)


@router.get("/api/decision-calls")
def decision_calls(limit: int = 100, user: User = Depends(require("approver", "ca"))):
    """The call log: no request text, only a hash, plus latency, estimated cost, route and model version."""
    with connect() as conn:
        return conn.execute(
            "select id, spec, item_id, kinds, model_version, request_hash, p::float as p, latency_ms, tokens_in,"
            " cost_usd::float as cost_usd, route, reason, http_status, bug, created_at"
            " from decision_call where tenant_id = %s order by id desc limit %s",
            (user.tenant_id, max(1, min(limit, 500)))).fetchall()
