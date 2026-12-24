import base64
import binascii
import hashlib
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..audit import audit
from ..auth import User, current_user, require
from ..db import connect
from ..intake.photo_api import _pdf_text
from ..leakage import guard
from ..rules.table import lookup
from . import evalset, parse, rules

router = APIRouter()
WHO = ("executive", "approver", "ca")
SUPPORTED = ("DRC-01C", "ASMT-10", "DRC-01")
# A demand (show cause) is answered by a CA or lawyer: the app gathers the facts and the evidence, and drafts nothing.
NO_DRAFT = ("DRC-01",)


class NoticeIn(BaseModel):
    type: str
    month_id: int
    head: str = Field(default="total", pattern="^(total|igst|cgst|sgst)$")
    served_on: date | None = None
    deadline: date | None = None
    stated_excess: Decimal | None = Field(default=None, ge=0)


def _get(conn, user: User, nid: int) -> dict:
    r = conn.execute("select * from notice where id = %s and tenant_id = %s", (nid, user.tenant_id)).fetchone()
    if not r:
        raise HTTPException(404, "No such notice")
    return r


def _view(r: dict, today: date | None = None) -> dict:
    today = today or date.today()
    left = rules.days_left(r["deadline"], today) if r["deadline"] else None
    return {"id": r["id"], "type": r["type"], "drafts": r["type"] not in NO_DRAFT, "period": r["period"], "head": r["head"], "served_on": r["served_on"], "deadline": r["deadline"], "deadline_source": r["deadline_source"],
            "days_left": left, "overdue": left is not None and left < 0, "stated_excess": str(r["stated_excess"]) if r["stated_excess"] is not None else None,
            "countdown": "Could not check: no deadline was given and the reply period is not verified" if left is None else
                         (f"{left} days left to reply" if left >= 0 else f"{-left} days past the reply deadline")}


def _record(conn, user: User, body: NoticeIn, period: str) -> int:
    deadline, src = body.deadline, "from the notice" if body.deadline else "none"
    if not deadline and body.served_on:
        rule = lookup(conn, "notice_reply_days", body.served_on, user.tenant_id)
        days = rule.value.get(body.type, rule.value.get("days")) if rule.usable and isinstance(rule.value, dict) else None  # one number, or one per notice type
        if isinstance(days, int):
            deadline, src = rules.deadline_from(body.served_on, days), "rule table (Verified)"
    nid = conn.execute("insert into notice (tenant_id, type, period, head, served_on, deadline, deadline_source, stated_excess, created_by) values (%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id",
                       (user.tenant_id, body.type, period, body.head, body.served_on, deadline, src, body.stated_excess, user.email)).fetchone()["id"]
    return nid


@router.post("/api/notices")
def create(body: NoticeIn, user: User = Depends(require(*WHO))):
    if body.type not in SUPPORTED:
        raise HTTPException(409, f"Notice type {body.type} is not supported. Supported: {', '.join(SUPPORTED)}. Nothing was recorded.")
    with connect() as conn:
        m = conn.execute("select period from month where id = %s and tenant_id = %s", (body.month_id, user.tenant_id)).fetchone()
        if not m:
            raise HTTPException(404, "No such month")
        nid = _record(conn, user, body, m["period"])
        audit(conn, user, "notice.create", "notice", nid, None, {"type": body.type, "period": m["period"], "head": body.head})
        return _view(_get(conn, user, nid))


class NoticeFile(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    base64: str = Field(max_length=11_000_000)


@router.post("/api/notices/from-pdf")
def upload(body: NoticeFile, user: User = Depends(require(*WHO))):
    """One notice PDF becomes one recorded and recomputed notice. Only what the text says is filled; the tax head is the total."""
    try:
        data = base64.b64decode(body.base64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, "The file could not be decoded")
    if not data.startswith(b"%PDF-") or len(data) > 8_000_000:
        raise HTTPException(422, "Use a PDF under 8 MB")
    text = _pdf_text(data, max_pages=15)[:20000]
    try:
        got = parse.parse(text)
    except parse.UnsupportedNotice as e:
        raise HTTPException(409, str(e))
    found = {k: v["value"] for k, v in got.items() if v}
    if "type" not in found or "period" not in found:
        raise HTTPException(422, "Could not read the notice type and month from this PDF. Record it by hand")
    digest = hashlib.sha256(data).hexdigest()
    with connect() as conn:
        conn.execute("select pg_advisory_xact_lock(hashtext('notice'), %s)", (user.tenant_id,))
        if conn.execute("select 1 from notice where tenant_id = %s and file_sha = %s", (user.tenant_id, digest)).fetchone():
            raise HTTPException(409, "This notice was already uploaded")
        m = conn.execute("select id from month where tenant_id = %s and period = %s", (user.tenant_id, found["period"])).fetchone()
        if not m:
            raise HTTPException(422, f"The notice is for {found['period']}, which has no bills loaded yet. Load that month first")
        try:
            new = NoticeIn(type=found["type"], month_id=m["id"], served_on=found.get("served_on"), deadline=found.get("deadline"), stated_excess=found.get("stated_excess"))
        except ValueError:
            raise HTTPException(422, "An amount or date in this PDF could not be read. Record it by hand")
        nid = _record(conn, user, new, found["period"])
        conn.execute("update notice set text = %s, parsed = %s, file_sha = %s where id = %s", (text, Jsonb(got), digest, nid))
        audit(conn, user, "notice.upload", "notice", nid, None, {"name": body.name, "found": sorted(found)})
        _recompute(conn, user, _get(conn, user, nid))
    return {"id": nid, "type": found["type"], "period": found["period"], "not_found": sorted(k for k, v in got.items() if not v)}


@router.get("/api/notices")
def list_(user: User = Depends(current_user)):
    with connect() as conn:
        return [_view(r) for r in conn.execute("select * from notice where tenant_id = %s order by deadline nulls last, id", (user.tenant_id,)).fetchall()]


def recompute_db(conn, tenant_id: int, period: str, head: str) -> dict:
    held = [r["period"] for r in conn.execute("select period from month where tenant_id = %s", (tenant_id,)).fetchall()]
    months = rules.months_up_to(held, period)
    per, invoices = [], []
    for m in months:
        g = guard.from_db(conn, tenant_id, m, head)
        per.append({"period": m, "claimed": g["claimed"], "supported": g["supported"], "excess": g["excess"], "unclaimed": g["unclaimed_on_portal"]})
        if m == period:
            ids = [i["book_id"] for i in g["invoices"]]
            pp = {r["id"]: r["period"] for r in conn.execute(
                "select s.record_id as id, p.period from match_status s join portal_record p on p.id = s.partner_id where s.side = 'book' and s.record_id = any(%s) and not s.duplicate", (ids,)).fetchall()}
            invoices = rules.attribute(g["invoices"], period, pp)
    return {"months": per, "total": rules.cumulative(per), "invoices": invoices, "gaps": rules.gaps(held, period)}


@router.post("/api/notices/{nid}/recompute")
def recompute(nid: int, user: User = Depends(require(*WHO))):
    with connect() as conn:
        return _recompute(conn, user, _get(conn, user, nid))


def _recompute(conn, user: User, n: dict) -> dict:
    nid = n["id"]
    out = recompute_db(conn, user.tenant_id, n["period"], n["head"])
    conn.execute("delete from notice_recompute where notice_id = %s", (nid,))
    for r in out["months"]:
        conn.execute("insert into notice_recompute (notice_id, period, claimed, supported, excess, unclaimed) values (%s,%s,%s,%s,%s,%s)", (nid, r["period"], r["claimed"], r["supported"], r["excess"], r["unclaimed"]))
    conn.execute("update notice set invoices = %s, gaps = %s, recomputed_at = now() where id = %s", (Jsonb(out["invoices"]), Jsonb(out["gaps"]), nid))
    audit(conn, user, "notice.recompute", "notice", nid, None, {"excess": out["months"][-1]["excess"] if out["months"] else None, "months": len(out["months"])})
    stated = n["stated_excess"]
    this = next((r for r in out["months"] if r["period"] == n["period"]), None)
    return {**_view(n), **out, "difference_from_notice": f"{Decimal(this['excess']) - stated:.2f}" if stated is not None and this else None,
            "note": "Recomputed from your books and the portal copy you loaded. This is arithmetic, not advice, and nothing is filed or sent."}


@router.get("/api/notices/{nid}")
def get(nid: int, user: User = Depends(current_user)):
    with connect() as conn:
        n = _get(conn, user, nid)
        months = conn.execute("select period, claimed::text, supported::text, excess::text, unclaimed::text from notice_recompute where notice_id = %s order by period", (nid,)).fetchall()
        return {**_view(n), "months": months, "total": rules.cumulative(months) if months else None, "invoices": n["invoices"], "gaps": n["gaps"],
                "recomputed": n["recomputed_at"] is not None}


@router.get("/api/notices-eval")
def eval_(user: User = Depends(current_user)):
    return evalset.run()
