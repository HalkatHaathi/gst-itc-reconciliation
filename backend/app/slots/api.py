from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..audit import audit
from ..auth import User, current_user, require
from ..db import connect
from . import guard, llm

router = APIRouter()
COLS = "slot, provider, base_url, model, capability_ok, capability_detail, enabled, checked_at, (key_cipher is not null) as key_set"


def _view(row: dict | None, slot: str) -> dict:
    if not row:
        return {"slot": slot, "provider": None, "base_url": None, "model": None, "capability_ok": False, "capability_detail": None, "enabled": False, "checked_at": None, "key_set": False}
    return {**row, "checked_at": row["checked_at"].isoformat() if row["checked_at"] else None}


def _get(conn, tenant_id: int, slot: str):
    return conn.execute(f"select {COLS} from model_slot where tenant_id = %s and slot = %s", (tenant_id, slot)).fetchone()


@router.get("/api/model-slots")
def list_slots(user: User = Depends(current_user)):
    with connect() as conn:
        return [_view(_get(conn, user.tenant_id, s), s) for s in llm.SLOTS]


class Slot(BaseModel):
    provider: Literal["anthropic", "openai", "openrouter", "compatible"]
    model: str = Field(min_length=1, max_length=200)
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = Field(default=None, min_length=8, max_length=500)


@router.put("/api/model-slots/{slot}")
def put_slot(slot: str, body: Slot, user: User = Depends(require("approver", "ca"))):
    if slot not in llm.SLOTS:
        raise HTTPException(404, "No such model slot")
    if body.provider == "compatible" and not body.base_url:
        raise HTTPException(422, "A compatible endpoint needs a base URL")
    base = llm.base_for(body.provider, body.base_url)
    try:
        guard.check_url(base)
    except guard.Refused as e:
        raise HTTPException(400, str(e))
    with connect() as conn:
        old = conn.execute("select provider, base_url, key_cipher from model_slot where tenant_id = %s and slot = %s", (user.tenant_id, slot)).fetchone()
        moved = old is None or (old["provider"], llm.base_for(old["provider"], old["base_url"])) != (body.provider, base)
        if body.api_key is None and moved:
            raise HTTPException(422, "Enter the API key again: a new key is required whenever the provider or address changes, so a saved key is never sent somewhere new")
        key = body.api_key or llm.decrypt(old["key_cipher"])
        ok, detail = llm.capability_check(conn, user.tenant_id, slot, body.provider, body.base_url, body.model, key)
        before = _view(_get(conn, user.tenant_id, slot), slot)
        conn.execute(
            "insert into model_slot (tenant_id, slot, provider, base_url, model, key_cipher, capability_ok, capability_detail, enabled, checked_at, updated_by)"
            " values (%s,%s,%s,%s,%s,%s,%s,%s,false,now(),%s)"
            " on conflict (tenant_id, slot) do update set provider = excluded.provider, base_url = excluded.base_url, model = excluded.model,"
            " key_cipher = excluded.key_cipher, capability_ok = excluded.capability_ok, capability_detail = excluded.capability_detail,"
            " enabled = false, checked_at = now(), updated_by = excluded.updated_by",
            (user.tenant_id, slot, body.provider, body.base_url, body.model, llm.encrypt(key) if body.api_key else old["key_cipher"], ok, detail, user.id))
        after = _view(_get(conn, user.tenant_id, slot), slot)
        audit(conn, user, "model_slot.save", "model_slot", slot, before, {**after, "key_changed": body.api_key is not None})
    return after


def _set_enabled(slot: str, on: bool, user: User):
    with connect() as conn:
        row = _get(conn, user.tenant_id, slot)
        if not row:
            raise HTTPException(404, "This slot has not been configured")
        if on and not row["capability_ok"]:
            raise HTTPException(409, "This slot failed its capability check and cannot be enabled")
        conn.execute("update model_slot set enabled = %s where tenant_id = %s and slot = %s", (on, user.tenant_id, slot))
        after = _view(_get(conn, user.tenant_id, slot), slot)
        audit(conn, user, "model_slot.enable" if on else "model_slot.disable", "model_slot", slot, _view(row, slot), after)
    return after


@router.post("/api/model-slots/{slot}/enable")
def enable(slot: str, user: User = Depends(require("approver", "ca"))):
    return _set_enabled(slot, True, user)


@router.post("/api/model-slots/{slot}/disable")
def disable(slot: str, user: User = Depends(require("approver", "ca"))):
    return _set_enabled(slot, False, user)


@router.get("/api/route-stats")
def route_stats(user: User = Depends(current_user)):
    """Latency, tokens and cost per model slot for this tenant, from slot calls."""
    with connect() as conn:
        out = [{"route": r["purpose"], "calls": r["calls"], "avg_latency_ms": r["ms"], "tokens_in": r["tin"], "tokens_out": r["tout"],
                 "cost_usd_per_1000": None, "cost_note": "priced by your own provider; tokens are reported instead"}
                for r in conn.execute(
                    "select purpose, count(*)::int as calls, coalesce(avg(latency_ms), 0)::float as ms, coalesce(sum(tokens_in), 0)::int as tin,"
                    " coalesce(sum(tokens_out), 0)::int as tout from slot_call where tenant_id = %s and purpose <> 'capability_check' group by purpose order by purpose",
                    (user.tenant_id,))]
    return out
