import secrets
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..audit import audit
from ..auth import User, allowed, current_user, require
from ..db import connect
from . import drafts, draft_eval
from .api import _month

router = APIRouter()
WHO = ("executive", "approver")
NOTE = "A draft for a person to edit and approve. The system does not send anything: copy it into your own email or messaging."


def _item(conn, user: User, item_id: int) -> dict:
    r = conn.execute("select i.*, s.status, s.status_state from chase_item i left join supplier s on s.tenant_id = i.tenant_id and s.gstin = i.supplier_gstin where i.id = %s and i.tenant_id = %s", (item_id, user.tenant_id)).fetchone()
    if not r:
        raise HTTPException(404, "No such chase item")
    return r


def _msg(conn, user: User, mid: int) -> dict:
    r = conn.execute("select * from chase_message where id = %s and tenant_id = %s for update", (mid, user.tenant_id)).fetchone()
    if not r:
        raise HTTPException(404, "No such message")
    return r


def _event(conn, user: User, mid: int, event: str, body: str | None = None, note: str | None = None):
    conn.execute("insert into chase_message_event (message_id, tenant_id, event, actor, role, body, note) values (%s,%s,%s,%s,%s,%s,%s)", (mid, user.tenant_id, event, user.email, user.role, body, note))


def _problems(conn, user: User, msg: dict, body: str) -> list[str]:
    item = _item(conn, user, msg["chase_item_id"])
    return drafts.check(body, item, item["period"], msg["language"], item["status"] == "cancelled" and item["status_state"] == "Verified")


class DraftIn(BaseModel):
    language: str | None = Field(default=None, pattern="^(en|hi)$")


@router.post("/api/chase/{item_id}/draft")
def draft(item_id: int, body: DraftIn, user: User = Depends(require(*WHO))):
    with connect() as conn:
        item = _item(conn, user, item_id)
        st = conn.execute("select language, tone, sender from chase_setting where tenant_id = %s", (user.tenant_id,)).fetchone() or {"language": "en", "tone": "polite", "sender": "Accounts team"}
        lang = body.language or st["language"]
        try:
            text = drafts.template(item, item["period"], lang, st["tone"], st["sender"])
        except drafts.NothingToSend as e:
            raise HTTPException(409, str(e))
        source, version, why = "template", None, None
        got, info = drafts.rewrite(conn, user.tenant_id, text, lang, st["tone"])
        if got is not None:
            bad = drafts.check(got, item, item["period"], lang)
            if bad:
                why = f"The model's wording failed the check ({', '.join(bad)[:120]}), so the plain template is used"
            else:
                text, source, version = got, "small model", info
        else:
            why = info
        problems = drafts.check(text, item, item["period"], lang)
        mid = conn.execute("insert into chase_message (tenant_id, chase_item_id, language, body, source, model_version, problems) values (%s,%s,%s,%s,%s,%s,%s) returning id",
                           (user.tenant_id, item_id, lang, text, source, version, Jsonb(problems))).fetchone()["id"]
        _event(conn, user, mid, "drafted", text, why or f"from {source}")
        audit(conn, user, "chase.draft", "chase_message", mid, None, {"item": item_id, "source": source, "language": lang})
    return {"id": mid, "body": text, "source": source, "problems": problems, "note": NOTE, "why": why}


class Edit(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


@router.put("/api/chase/messages/{mid}")
def edit(mid: int, body: Edit, user: User = Depends(require(*WHO))):
    with connect() as conn:
        m = _msg(conn, user, mid)
        if m["state"] in ("approved", "copied"):
            raise HTTPException(409, "An approved message cannot be changed; draft a new one")
        problems = _problems(conn, user, m, body.body)
        conn.execute("update chase_message set body = %s, state = 'edited', problems = %s where id = %s", (body.body, Jsonb(problems), mid))
        _event(conn, user, mid, "edited", body.body)
        audit(conn, user, "chase.edit", "chase_message", mid, {"body": m["body"]}, {"body": body.body})
    return {"state": "edited", "problems": problems}


class Approve(BaseModel):
    override_reason: str | None = Field(default=None, max_length=300)


@router.post("/api/chase/messages/{mid}/approve")
def approve(mid: int, body: Approve, user: User = Depends(require(*WHO))):
    """A message that fails the check can be approved only by an Approver, with a reason that is logged."""
    with connect() as conn:
        m = _msg(conn, user, mid)
        if m["state"] in ("approved", "copied"):
            raise HTTPException(409, "Already approved")
        problems = _problems(conn, user, m, m["body"])
        reason = (body.override_reason or "").strip()
        if problems and not (reason and allowed(user, "approver")):
            raise HTTPException(409, {"message": "The draft fails the check; edit it" + (", or an Approver may approve it with a reason" if not allowed(user, "approver") else ", or give a reason to approve it as it is"), "problems": problems})
        conn.execute("update chase_message set state = 'approved', approved_by = %s, approved_at = now(), problems = %s, reply_token = %s, reply_until = current_date + 30 where id = %s",
                     (user.id, Jsonb(problems), secrets.token_urlsafe(24), mid))
        _event(conn, user, mid, "approved", m["body"], f"override: {reason}" if problems else None)
        audit(conn, user, "chase.approve", "chase_message", mid, {"state": m["state"]}, {"state": "approved", "problems": problems, "override": reason or None})
    return {"state": "approved", "problems": problems}


@router.post("/api/chase/messages/{mid}/copied")
def copied(mid: int, user: User = Depends(require(*WHO))):
    """Records that a person took the approved text to send it through their own channel. The system sends nothing."""
    with connect() as conn:
        m = _msg(conn, user, mid)
        if m["state"] != "approved":
            raise HTTPException(409, "Only an approved message can be taken for sending")
        conn.execute("update chase_message set state = 'copied' where id = %s", (mid,))
        _event(conn, user, mid, "copied_for_sending", None, "sent by the person through their own channel")
        audit(conn, user, "chase.copied", "chase_message", mid, None, None)
    return {"state": "copied", "body": m["body"]}


@router.get("/api/months/{month_id}/chase/messages")
def month_messages(month_id: int, user: User = Depends(current_user)):
    with connect() as conn:
        period = _month(conn, user, month_id)
        msgs = conn.execute("select m.id, m.chase_item_id, m.language, m.body, m.state, m.source, m.problems, u.email as approved_by, m.approved_at, m.reply_token, m.reply_until::text as reply_until,"
                            " (select json_agg(json_build_object('answer', r.answer, 'filed_on', r.filed_on, 'as_filed', r.as_filed, 'note', r.note, 'at', r.at) order by r.id desc) from supplier_reply r where r.chase_item_id = m.chase_item_id) as replies"
                            " from chase_message m join chase_item i on i.id = m.chase_item_id"
                            " left join app_user u on u.id = m.approved_by where m.tenant_id = %s and i.period = %s order by m.id", (user.tenant_id, period)).fetchall()
        ev = conn.execute("select e.message_id, e.event, e.actor, e.role, e.note, e.at from chase_message_event e join chase_message m on m.id = e.message_id join chase_item i on i.id = m.chase_item_id"
                          " where e.tenant_id = %s and i.period = %s order by e.id", (user.tenant_id, period)).fetchall()
    for m in msgs:
        m["log"] = [e for e in ev if e["message_id"] == m["id"]]
        m["approved_at"] = m["approved_at"].isoformat() if m["approved_at"] else None
        for e in m["log"]:
            e["at"] = e["at"].isoformat()
    return {"note": NOTE, "messages": msgs}


@router.get("/api/chase/messages-eval")
def eval_(user: User = Depends(current_user)):
    return draft_eval.run()


def _by_link(conn, token: str) -> dict:
    r = conn.execute("select m.chase_item_id, m.reply_until, i.tenant_id, i.period, i.supplier_gstin, i.supplier_name, i.invoices, t.name as company from chase_message m"
                     " join chase_item i on i.id = m.chase_item_id join tenant t on t.id = i.tenant_id where m.reply_token = %s and m.state in ('approved', 'copied')", (token,)).fetchone()
    if not r or r["reply_until"] < date.today():
        raise HTTPException(404, "This link does not work or has expired. Please contact the company directly.")
    return r


@router.get("/api/reply/{token}")
def reply_form(token: str):
    """What the supplier sees: who asks, for which month, and only the bills in question. No sign-in."""
    with connect() as conn:
        r = _by_link(conn, token)
        last = conn.execute("select answer, filed_on::text, as_filed, note, at from supplier_reply where chase_item_id = %s order by id desc limit 1", (r["chase_item_id"],)).fetchone()
    return {"company": r["company"], "supplier_name": r["supplier_name"], "supplier_gstin": r["supplier_gstin"], "period": r["period"], "until": r["reply_until"].isoformat(),
            "bills": [{k: i.get(k) for k in ("invoice_no", "tax")} for i in r["invoices"]], "last": last}


class Reply(BaseModel):
    answer: Literal["filed", "will_file", "not_ours"]
    filed_on: date | None = None
    as_filed: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=1000)


@router.post("/api/reply/{token}")
def reply(token: str, body: Reply):
    """Stored as the supplier's word, shown to the company's team. It does not change any figure: only the next GSTR-2B does."""
    if body.answer != "not_ours" and not body.filed_on:
        raise HTTPException(422, "Give the date you filed, or the date you will file")
    with connect() as conn:
        r = _by_link(conn, token)
        if conn.execute("select count(*)::int as n from supplier_reply where chase_item_id = %s", (r["chase_item_id"],)).fetchone()["n"] >= 20:
            raise HTTPException(429, "Too many answers on this link. Please contact the company directly.")
        rid = conn.execute("insert into supplier_reply (chase_item_id, answer, filed_on, as_filed, note) values (%s, %s, %s, %s, %s) returning id",
                           (r["chase_item_id"], body.answer, body.filed_on, (body.as_filed or "").strip() or None, (body.note or "").strip() or None)).fetchone()["id"]
        audit(conn, User(None, r["tenant_id"], f"supplier {r['supplier_gstin']} (reply link)", "supplier"), "supplier.reply", "chase_item", r["chase_item_id"], None, {"reply": rid, **body.model_dump(mode="json")})
    return {"saved": True}
