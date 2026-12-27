from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .audit import audit
from .auth import User, auditor_months, check_password, current_user, make_token, member, require
from .db import connect, init
from .explain.api import router as explain_router
from .slots.api import router as slots_router
from .leakage.api import router as leakage_router
from .ims.api import router as ims_router
from .law.api import router as law_router
from .law.embed import EmbedderUnavailable
from .policy.api import router as policy_router
from .freshness.api import router as freshness_router
from .eligibility.api import router as eligibility_router
from .eligibility.pay_api import router as pay_router
from .eligibility.rcm_api import router as rcm_router
from .eligibility.part_d_api import router as part_d_router
from .intake.api import router as intake_router
from .intake.photo_api import router as photo_router
from .suppliers.api import router as chase_router
from .suppliers.messages_api import router as messages_router
from .notice.api import router as notice_router
from .notice.reply_api import router as reply_router
from .notice.evidence_api import router as evidence_router
from .ops import router as ops_router
from .results import router as results_router
from .signup import router as signup_router
from .owner import router as owner_router, signed_figures
from .export import router as export_router
from .reports import router as reports_router
from .leakage import carry
from .match.api import open_problems
from .match.api import router as match_router
from .baseline.api import router as baseline_router
from .rules.api import router as rules_router
from .team import router as team_router
from .work import router as work_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    init()
    yield


app = FastAPI(lifespan=lifespan)


@app.exception_handler(EmbedderUnavailable)
def embedder_unavailable(_, e: EmbedderUnavailable):
    return JSONResponse({"detail": str(e)}, 503)


app.include_router(match_router)
app.include_router(rules_router)
app.include_router(baseline_router)
app.include_router(explain_router)
app.include_router(slots_router)
app.include_router(leakage_router)
app.include_router(ims_router)
app.include_router(law_router)
app.include_router(policy_router)
app.include_router(freshness_router)
app.include_router(eligibility_router)
app.include_router(pay_router)
app.include_router(rcm_router)
app.include_router(part_d_router)
app.include_router(intake_router)
app.include_router(photo_router)
app.include_router(chase_router)
app.include_router(messages_router)
app.include_router(notice_router)
app.include_router(reply_router)
app.include_router(evidence_router)
app.include_router(ops_router)
app.include_router(results_router)
app.include_router(signup_router)
app.include_router(owner_router)
app.include_router(team_router)
app.include_router(work_router)
app.include_router(export_router)
app.include_router(reports_router)


class Login(BaseModel):
    email: str
    password: str


@app.get("/health")
def health():
    return {"ok": True}


MAX_FAILURES, LOCK_MINUTES = 10, 15


@app.post("/api/login")
def login(body: Login):
    key = body.email.strip().lower()[:200]
    with connect() as conn:
        if conn.execute("select count(*)::int as n from login_failure where email = %s and at > now() - make_interval(mins => %s)", (key, LOCK_MINUTES)).fetchone()["n"] >= MAX_FAILURES:
            raise HTTPException(429, f"Too many wrong passwords for this email. Wait {LOCK_MINUTES} minutes and try again")
        row = conn.execute("select * from app_user where email in (%s, %s) order by email = %s desc limit 1", (body.email, key, body.email)).fetchone()
        if not row or not check_password(body.password, row["password_hash"]):
            conn.execute("delete from login_failure where at < now() - interval '1 day'")
            conn.execute("insert into login_failure (email) values (%s)", (key,))
            conn.commit()  # the HTTPException below would otherwise roll this back
            raise HTTPException(401, "Wrong email or password")
        conn.execute("delete from login_failure where email = %s", (key,))
        place = member(conn, row["id"])
        if not place:  # removed from every company
            raise HTTPException(401, "Wrong email or password")
        user = User(row["id"], place["tenant_id"], row["email"], place["role"])
        audit(conn, user, "login", "user", user.id)
    return {"token": make_token(user.id), "role": user.role, "email": user.email}


@app.get("/api/me")
def me(user: User = Depends(current_user)):
    with connect() as conn:
        t = conn.execute("select name, gstin, (select count(*)::int from team_member where tenant_id = t.id) as team, (select count(*)::int from team_member where user_id = %s) as companies,"
                         " (select must_change from app_user where id = %s) as must_change from tenant t where id = %s", (user.id, user.id, user.tenant_id)).fetchone()
    return {"id": user.id, "email": user.email, "role": user.role, "tenant": t["name"], "gstin": t["gstin"], "team": t["team"], "companies": t["companies"], "must_change": t["must_change"]}


@app.get("/api/months")
def months(user: User = Depends(current_user)):
    with connect() as conn:
        rows = conn.execute(
            "select m.id, m.period, m.status, m.invoice_count,"
            " (select count(*) from book_record b where b.tenant_id = m.tenant_id and b.period = m.period)::int as books,"
            " (select count(*) from portal_record p where p.tenant_id = m.tenant_id and p.period = m.period)::int as portal"
            " from month m where m.tenant_id = %s and (%s::text[] is null or m.period = any(%s)) order by m.period desc",
            (user.tenant_id, seen := auditor_months(conn, user.id, user.tenant_id) if user.role == "auditor" else None, seen),
        ).fetchall()
        changed = settings_changed(conn, user)
        return [{**r, "needs_other": other_signers(conn, user, r["period"]), "settings_changed": changed} for r in rows]


def other_signers(conn, user: User, period: str) -> list[str]:
    """Who must sign this month instead of this person: nobody, unless they loaded or changed it and someone who did not can sign."""
    if not conn.execute("select 1 from month_change where tenant_id = %s and period = %s and user_id = %s", (user.tenant_id, period, user.id)).fetchone():
        return []
    return [r["email"] for r in conn.execute(
        "select email from team_member t where tenant_id = %s and role in ('owner', 'approver') and user_id <> %s"
        " and not exists (select 1 from month_change c where c.tenant_id = t.tenant_id and c.period = %s and c.user_id = t.user_id) order by email", (user.tenant_id, user.id, period)).fetchall()]


# Settings that move the figures of every month. They do not stop a sign-off, but the person signing is shown them.
SETTINGS = {
    "purchase.answer": "what suppliers sell", "business.sells_exempt": "whether you sell anything with no GST", "eligibility.map": "expense categories",
    "policy.change": "company policy", "match.settings": "matching tolerance", "supplier_tax_status.set": "whether suppliers paid their tax",
    "mixed_use.ledgers": "mixed-use ledgers", "scope.set": "GST registration type",
}


def settings_changed(conn, user: User) -> list[str]:
    """Settings changed since the last sign-off, where the company has a second person who could have signed."""
    if not conn.execute("select 1 from team_member where tenant_id = %s and role in ('owner', 'approver') and user_id <> %s", (user.tenant_id, user.id)).fetchone():
        return []
    rows = conn.execute(
        "select distinct action from audit_event where tenant_id = %(t)s and action = any(%(a)s) and id > coalesce("
        "(select max(id) from audit_event where tenant_id = %(t)s and action = 'month.status' and after->>'status' = 'approved'), 0)",
        {"t": user.tenant_id, "a": list(SETTINGS)}).fetchall()
    return sorted(SETTINGS[r["action"]] for r in rows)


class StatusChange(BaseModel):
    status: Literal["open", "in_review", "approved"]
    confirm_open: bool = False  # the approver has seen what is still unresolved


@app.post("/api/months/{month_id}/status")
def set_status(month_id: int, body: StatusChange, user: User = Depends(require("approver"))):
    with connect() as conn:
        before = conn.execute(
            "select id, period, status from month where id = %s and tenant_id = %s for update", (month_id, user.tenant_id)  # nothing loads or changes while it is being signed
        ).fetchone()
        if not before:
            raise HTTPException(404, "No such month")
        after = {"status": body.status}
        if body.status == "approved":
            others = other_signers(conn, user, before["period"])
            if others:
                raise HTTPException(409, f"You loaded or changed this month's data, so a second person must sign it off: {' or '.join(others)}")
            found = open_problems(conn, user, before["period"])
            changed = settings_changed(conn, user)
            if (found or changed) and not body.confirm_open:
                left = [f"{n} {k.replace('_', ' ').replace('gstr2b', 'GSTR-2B')}" for k, n in found.items()] + [f"a changed setting ({c})" for c in changed]
                raise HTTPException(409, "This month still has " + ", ".join(left) + ". Confirm to approve it anyway.")
            after |= found
            if changed:
                after["settings_changed"] = changed  # what was open at the moment of approval goes on the record
            carry.roll(conn, user.tenant_id, before["period"])
            after["claimed"] = signed_figures(conn, user.tenant_id, before["period"])  # later months can change the sums, so keep what was signed
        conn.execute("update month set status = %s where id = %s and tenant_id = %s", (body.status, month_id, user.tenant_id))
        audit(conn, user, "month.status", "month", month_id, {"status": before["status"]}, after)
    return {"id": month_id, "status": body.status}


@app.get("/api/audit")
def audit_log(
    actor: str | None = None,
    object_type: str | None = None,
    object_id: str | None = None,
    since: str | None = None,
    until: str | None = None,
    user: User = Depends(require("approver", "ca", "auditor")),
):
    where, args = ["tenant_id = %s"], [user.tenant_id]
    for clause, value in (
        ("actor_email = %s", actor), ("object_type = %s", object_type), ("object_id = %s", object_id),
        ("at >= %s::timestamptz", since), ("at <= %s::timestamptz", until),
    ):
        if value:
            where.append(clause)
            args.append(value)
    with connect() as conn:
        return conn.execute(
            "select id, at, tenant_id, actor_email, role, action, object_type, object_id, before, after"
            f" from audit_event where {' and '.join(where)} order by id desc limit 500",
            args,
        ).fetchall()
