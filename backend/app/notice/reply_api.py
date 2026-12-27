from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..audit import audit
from ..auth import User, current_user, require
from ..db import connect
from ..law import checker, store
from ..slots import llm
from . import parse, reply, rules
from .api import NO_DRAFT, SUPPORTED, WHO, _get, _view

router = APIRouter()
NOTE = "A draft for a CA or Approver to review. It states recomputed facts and cites; it does not predict an outcome. Nothing is filed, uploaded or sent from here."
QUERY = "input tax credit claimed in the return exceeds the credit available in the auto-drafted statement"


class Text(BaseModel):
    text: str = Field(min_length=20, max_length=20000)


@router.post("/api/notices/{nid}/text")
def read_text(nid: int, body: Text, user: User = Depends(require(*WHO))):
    """Reads the typed notice. Fields found fill empty ones only; a field that disagrees with what is already recorded is reported, not applied."""
    try:
        got = parse.parse(body.text)
    except parse.UnsupportedNotice as e:
        raise HTTPException(409, str(e))
    with connect() as conn:
        n = _get(conn, user, nid)
        have = {"type": n["type"], "period": n["period"], "stated_excess": str(n["stated_excess"]) if n["stated_excess"] is not None else None,
                "served_on": n["served_on"].isoformat() if n["served_on"] else None, "deadline": n["deadline"].isoformat() if n["deadline"] else None}
        conflicts, applied = [], []
        for k, v in got.items():
            if not v:
                continue
            if have[k] is None:
                conn.execute(f"update notice set {k} = %s where id = %s", (v["value"], nid))
                if k == "deadline":
                    conn.execute("update notice set deadline_source = 'from the notice text' where id = %s", (nid,))
                applied.append(k)
            elif Decimal(have[k]) != Decimal(v["value"]) if k == "stated_excess" else have[k] != v["value"]:
                conflicts.append({"field": k, "recorded": have[k], "in_the_text": v["value"], "quote": v["quote"]})
        conn.execute("update notice set text = %s, parsed = %s where id = %s", (body.text, Jsonb(got), nid))
        audit(conn, user, "notice.read_text", "notice", nid, None, {"applied": applied, "conflicts": [c["field"] for c in conflicts]})
    return {"fields": got, "applied": applied, "conflicts": conflicts, "not_found": [k for k, v in got.items() if not v],
            "note": "Each field shows the exact words it was read from. A scan or photo of a notice is not read here."}


def _material(conn, n: dict):
    months = [dict(r) for r in conn.execute("select period, claimed::text, supported::text, excess::text, unclaimed::text from notice_recompute where notice_id = %s order by period", (n["id"],)).fetchall()]
    if not months:
        raise HTTPException(409, "Recompute the notice first; the reply is written from the recompute")
    total = rules.cumulative(months)
    this = next((m for m in months if m["period"] == n["period"]), None)
    diff = f"{Decimal(this['excess']) - n['stated_excess']:.2f}" if n["stated_excess"] is not None and this else None
    return months, total, n["invoices"], diff


def _citations(conn, user: User, period: str) -> list[dict]:
    try:
        hits = store.search(conn, QUERY, date.fromisoformat(period + "-28"), "hybrid", 2)
    except Exception:  # no corpus indexed, or the embedder is unavailable: the draft goes without references and says so
        return []
    return [{"chunk_id": h["chunk_id"], "title": h["title"], "quote": " ".join(h["text"].split())[:200], "text": h["text"]} for h in hits
            if h.get("section_ref") != "17"]  # blocked purchases say nothing about a claim exceeding the portal


def _doubts(conn, user: User, body: str, cites: list[dict]) -> list[str]:
    """A model's reading of the draft against the cited law and the company's own uploaded documents."""
    if not any(llm.ready(conn, user.tenant_id, s) for s in ("strong", "small")):
        return []  # nobody would read the passages, so the draft is not sent out to be embedded
    try:
        own = store.search(conn, body[:2000], None, "hybrid", 3, tenant_id=user.tenant_id)
    except Exception:
        own = []
    return [f"not_supported_by_documents: {s}" for s in checker.unsupported(conn, user.tenant_id, body, [c.get("text", "") for c in cites] + [h["text"] for h in own])]


def _problems(conn, n: dict, body: str, cites: list[dict]) -> list[str]:
    months, total, inv, diff = _material(conn, n)
    ver = store.verify_citations(conn, [{"chunk_id": c["chunk_id"], "quote": c["quote"]} for c in cites], date.fromisoformat(n["period"] + "-28"))
    return reply.check(body, reply.facts(n, months, total, inv, diff), cites, ver)


def _draft(conn, user: User, rid: int) -> dict:
    r = conn.execute("select * from reply_draft where id = %s and tenant_id = %s for update", (rid, user.tenant_id)).fetchone()
    if not r:
        raise HTTPException(404, "No such draft")
    return r


def _out(r: dict) -> dict:
    return {"id": r["id"], "notice_id": r["notice_id"], "body": r["body"], "citations": [{"chunk_id": c["chunk_id"], "title": c["title"], "quote": c["quote"]} for c in r["citations"]],
            "problems": r["problems"], "state": r["state"], "marked_by": r["marked_by"], "note": NOTE, "no_citations": not r["citations"]}


@router.post("/api/notices/{nid}/reply")
def make(nid: int, user: User = Depends(require(*WHO))):
    with connect() as conn:
        n = _get(conn, user, nid)
        if n["type"] not in SUPPORTED:
            raise HTTPException(409, "This notice type is not supported")
        if n["type"] in NO_DRAFT:
            raise HTTPException(409, "A demand notice is answered by a CA or a lawyer. Use the figures and the evidence pack here; no reply is drafted")
        months, total, inv, diff = _material(conn, n)
        cites = _citations(conn, user, n["period"])
        body = reply.draft(n, months, total, inv, diff, cites)
        problems = _problems(conn, n, body, cites)
        rid = conn.execute("insert into reply_draft (tenant_id, notice_id, body, citations, problems, created_by) values (%s,%s,%s,%s,%s,%s) returning id",
                           (user.tenant_id, nid, body, Jsonb(cites), Jsonb(problems), user.email)).fetchone()["id"]
        audit(conn, user, "notice.reply_draft", "reply_draft", rid, None, {"notice": nid, "problems": problems, "citations": len(cites)})
        return _out(_draft(conn, user, rid))


class Edit(BaseModel):
    body: str = Field(min_length=1, max_length=20000)


@router.put("/api/notices/{nid}/reply/{rid}")
def edit(nid: int, rid: int, body: Edit, user: User = Depends(require(*WHO))):
    with connect() as conn:
        n, r = _get(conn, user, nid), _draft(conn, user, rid)
        if r["notice_id"] != nid:
            raise HTTPException(404, "No such draft")
        problems = _problems(conn, n, body.body, r["citations"]) + _doubts(conn, user, body.body, r["citations"])
        conn.execute("update reply_draft set body = %s, problems = %s, state = 'draft', edited_by = %s, marked_by = null, marked_at = null where id = %s", (body.body, Jsonb(problems), user.email, rid))
        audit(conn, user, "notice.reply_edit", "reply_draft", rid, {"body": r["body"], "state": r["state"]}, {"body": body.body, "problems": problems})
        return _out(_draft(conn, user, rid))


@router.post("/api/notices/{nid}/reply/{rid}/ready")
def ready(nid: int, rid: int, user: User = Depends(require("approver", "ca"))):
    """Marks the draft ready for a person to use. It still goes nowhere: the system has no way to file or send."""
    with connect() as conn:
        n, r = _get(conn, user, nid), _draft(conn, user, rid)
        if r["notice_id"] != nid:
            raise HTTPException(404, "No such draft")
        problems = _problems(conn, n, r["body"], r["citations"]) + _doubts(conn, user, r["body"], r["citations"])
        if problems:
            conn.execute("update reply_draft set problems = %s where id = %s", (Jsonb(problems), rid))
            raise HTTPException(409, {"message": "The draft fails the checks; edit it", "problems": problems})
        conn.execute("update reply_draft set state = 'ready', marked_by = %s, marked_at = now() where id = %s", (user.email, rid))
        audit(conn, user, "notice.reply_ready", "reply_draft", rid, {"state": r["state"]}, {"state": "ready"})
        return _out(_draft(conn, user, rid))


@router.get("/api/notices/{nid}/reply")
def list_(nid: int, user: User = Depends(current_user)):
    with connect() as conn:
        _get(conn, user, nid)
        return [_out(r) for r in conn.execute("select * from reply_draft where notice_id = %s and tenant_id = %s order by id", (nid, user.tenant_id)).fetchall()]
