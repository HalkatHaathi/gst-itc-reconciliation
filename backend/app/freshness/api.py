from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..audit import audit
from ..auth import User, current_user, require
from ..db import connect
from ..law import fetch
from . import monitor

router = APIRouter(prefix="/api/freshness")


class Watch(BaseModel):
    url: str
    label: str
    kind: str = "official"
    rule_keys: list[str] = []
    specs: list[str] = []


@router.post("/watch")
def add_watch(body: Watch, user: User = Depends(require("ca"))):
    if not monitor.official_https(body.url):
        raise HTTPException(400, f"Only https pages on the official list can be watched ({', '.join(fetch.ALLOWLIST)})")
    with connect() as conn:
        known = {r["key"] for r in conn.execute("select key from rule where retired_at is null").fetchall()}
        if not set(body.rule_keys) <= known:
            raise HTTPException(422, "Unknown rule key: " + ", ".join(sorted(set(body.rule_keys) - known)))
        from psycopg.types.json import Jsonb
        try:
            wid = conn.execute("insert into watch (url, label, kind, rule_keys, specs, added_by) values (%s,%s,%s,%s,%s,%s) returning id",
                               (body.url, body.label.strip() or body.url, body.kind, Jsonb(body.rule_keys), Jsonb(body.specs), user.id)).fetchone()["id"]
        except Exception:
            raise HTTPException(409, "This page is already watched")
        audit(conn, user, "freshness.watch", "watch", wid, None, body.model_dump())
    return {"id": wid}


@router.get("/watch")
def list_watch(user: User = Depends(current_user)):
    with connect() as conn:
        return conn.execute("select id, url, label, rule_keys, specs, last_checked_at, last_result from watch order by id").fetchall()


@router.post("/run")
def run(user: User = Depends(require("ca"))):
    """On demand. A schedule calls the same code (python -m app.freshness.cli TENANT_ID)."""
    with connect() as conn:
        results = monitor.run_all(conn, user.tenant_id)
        audit(conn, user, "freshness.run", "watch", "all", None, {"results": [{k: r[k] for k in ("url", "status")} for r in results]})
    return {"results": results}


def _change(conn, user: User, c: dict) -> dict:
    watch = conn.execute("select * from watch where id = %s", (c["watch_id"],)).fetchone()
    return {"id": c["id"], "url": watch["url"], "label": watch["label"], "detected_at": c["detected_at"].isoformat(), "added": c["added"], "removed": c["removed"], "note": c["note"],
            **monitor.impact(conn, user.tenant_id, watch, watch["rule_keys"]),
            "proposals": conn.execute("select count(*) as n from change_proposal where change_id = %s", (c["id"],)).fetchone()["n"]}


@router.get("/changes")
def changes(user: User = Depends(current_user)):
    with connect() as conn:
        return [_change(conn, user, c) for c in conn.execute("select * from doc_change order by id desc").fetchall()]


class Propose(BaseModel):
    rule_key: str
    proposed_value: Any
    passage: str


# A proposal as this company sees it: its status is this company's decision, not another company's.
MINE = ("select p.id, p.change_id, p.rule_key, p.proposed_value, p.passage, p.chunk_id, p.source, p.model_version,"
        " coalesce(d.status, 'proposed') as status, d.note, d.decided_at from change_proposal p left join proposal_decision d on d.proposal_id = p.id and d.tenant_id = %s")


def _one(conn, user: User, pid: int) -> dict:
    p = conn.execute(MINE + " where p.id = %s", (user.tenant_id, pid)).fetchone()
    if not p:
        raise HTTPException(404, "No such proposal")
    return p


def _decide(conn, user: User, pid: int, status: str, note: str | None) -> dict:
    """Records this company's decision once; a second one, even at the same moment, is refused."""
    p = _one(conn, user, pid)
    if not conn.execute("insert into proposal_decision (proposal_id, tenant_id, status, decided_by, note) values (%s, %s, %s, %s, %s) on conflict do nothing returning 1",
                        (pid, user.tenant_id, status, user.id, note)).fetchone():
        raise HTTPException(409, f"Already {p['status']}")
    return p


def _proposal_row(p: dict) -> dict:
    return {**{k: p[k] for k in ("id", "change_id", "rule_key", "proposed_value", "passage", "chunk_id", "source", "model_version", "status", "note")},
            "decided_at": p["decided_at"].isoformat() if p["decided_at"] else None}


@router.post("/changes/{change_id}/proposals")
def propose(change_id: int, body: Propose, user: User = Depends(require("ca"))):
    with connect() as conn:
        c = conn.execute("select * from doc_change where id = %s", (change_id,)).fetchone()
        if not c:
            raise HTTPException(404, "No such change")
        watch = conn.execute("select * from watch where id = %s", (c["watch_id"],)).fetchone()
        try:
            pid = monitor.add_proposal(conn, c, watch, body.rule_key, body.proposed_value, body.passage, "person")
        except monitor.Invalid as e:
            raise HTTPException(422, str(e))
        audit(conn, user, "freshness.propose", "change_proposal", pid, None, body.model_dump())
        return _proposal_row(_one(conn, user, pid))


@router.get("/proposals")
def proposals(user: User = Depends(current_user)):
    with connect() as conn:
        return [_proposal_row(p) for p in conn.execute(MINE + " order by p.id desc", (user.tenant_id,)).fetchall()]


class Approve(BaseModel):
    source_checked: str | None = None
    effective_from: date | None = None
    note: str | None = None


@router.post("/proposals/{pid}/approve")
def approve(pid: int, body: Approve, user: User = Depends(require("ca"))):
    source = (body.source_checked or "").strip()
    if not source or body.effective_from is None:
        raise HTTPException(422, "Name the source you checked and the date the change takes effect")
    with connect() as conn:
        p = _decide(conn, user, pid, "approved", body.note)
        try:
            rid = monitor.approve(conn, user, p, source, body.effective_from, body.note)
        except monitor.Invalid as e:
            raise HTTPException(409, str(e))
        conn.execute("update proposal_decision set new_rule_id = %s where proposal_id = %s and tenant_id = %s", (rid, pid, user.tenant_id))
        audit(conn, user, "freshness.approve", "change_proposal", pid, {"status": "proposed"}, {"status": "approved", "rule_key": p["rule_key"], "value": p["proposed_value"], "effective_from": body.effective_from.isoformat(), "source": source})
    return {"id": pid, "rule_id": rid}


class Reject(BaseModel):
    note: str | None = None


@router.post("/proposals/{pid}/reject")
def reject(pid: int, body: Reject, user: User = Depends(require("ca"))):
    with connect() as conn:
        _decide(conn, user, pid, "rejected", body.note)
        audit(conn, user, "freshness.reject", "change_proposal", pid, {"status": "proposed"}, {"status": "rejected", "note": body.note})
    return {"id": pid}


class Hit(BaseModel):
    url: str
    title: str = ""
    snippet: str = ""


class Hits(BaseModel):
    hits: list[Hit]
    query: str | None = None


@router.post("/leads")
def add_leads(body: Hits, user: User = Depends(current_user)):
    """Search results from anywhere. Every one is an Unverified lead. An official address is marked so a CA can watch it; nothing here reaches the corpus or the rule table."""
    n = 0
    with connect() as conn:
        for h in body.hits[:100]:
            host = (h.url.split("/")[2] if "://" in h.url else "")[:200]
            n += conn.execute("insert into lead (url, host, title, snippet, official, query, found_by) values (%s,%s,%s,%s,%s,%s,%s) on conflict (url) do nothing",
                              (h.url[:1000], host, h.title[:300], h.snippet[:1000], monitor.official_https(h.url), body.query, user.id)).rowcount
    return {"added": n}


@router.get("/leads")
def leads(user: User = Depends(current_user)):
    with connect() as conn:
        rows = conn.execute("select id, url, host, title, snippet, official, state, query, found_at from lead order by id desc").fetchall()
    return [{**r, "found_at": r["found_at"].isoformat(), "citable": False} for r in rows]
