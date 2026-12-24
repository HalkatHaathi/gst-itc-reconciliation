"""People and companies: the owner adds people with a one-time password, and one login can move between several GST numbers.

Each GST number is its own company here, with its own books, months, people and sign-off, because that is how the law treats it.
"""
import hashlib
import hmac
import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import owner
from .audit import audit
from .auth import User, check_password, current_user, hash_password, make_token, require
from .db import connect
from .signup import Company, add_company, clean_email, good_password

router = APIRouter()


def _runs_team(conn, user: User) -> None:
    """The owner looks after people. A company set up before owners existed has none, so there its approver does."""
    if user.role == "owner":
        return
    if user.role == "approver" and not conn.execute("select 1 from team_member where tenant_id = %s and role = 'owner'", (user.tenant_id,)).fetchone():
        return
    raise HTTPException(403, "Only the owner can add or remove people")


@router.get("/api/team")
def team(user: User = Depends(current_user)):
    with connect() as conn:
        return conn.execute("select user_id, email, role, must_change as waiting, false as invited, array(select period from auditor_month a where a.user_id = m.user_id and a.tenant_id = m.tenant_id order by 1) as months"
                            " from team_member m where tenant_id = %s union all select m.user_id, u.email, m.role, false, true, array(select period from auditor_month a where a.user_id = m.user_id and a.tenant_id = m.tenant_id order by 1)"
                            " from membership m join app_user u on u.id = m.user_id where m.tenant_id = %s and not m.accepted order by email", (user.tenant_id, user.tenant_id)).fetchall()


ROLE = Literal["owner", "executive", "approver", "ca", "auditor"]


def _hashed(code: str) -> str:
    return hashlib.sha256(code.strip().encode()).hexdigest()


def _months(conn, user: User, uid: int, role: str, months: list[str] | None) -> None:
    """An auditor sees only the months chosen, or every month when none are."""
    conn.execute("delete from auditor_month where user_id = %s and tenant_id = %s", (uid, user.tenant_id))
    for p in set(months or []) if role == "auditor" else ():
        conn.execute("insert into auditor_month (user_id, tenant_id, period) values (%s, %s, %s)", (uid, user.tenant_id, p))


class Person(BaseModel):
    email: str = Field(min_length=5, max_length=200)
    role: ROLE
    months: list[Annotated[str, Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]] | None = Field(default=None, max_length=36)


@router.post("/api/team")
def add_person(body: Person, user: User = Depends(current_user)):
    email = clean_email(body.email)
    with connect() as conn:
        _runs_team(conn, user)
        conn.execute("select pg_advisory_xact_lock(hashtext('signup'))")
        who = conn.execute("select id, tenant_id, active from app_user where lower(email) = %s", (email,)).fetchone()
        password = code = None
        if who and conn.execute("select 1 from team_member where user_id = %s and tenant_id = %s union all select 1 from membership where user_id = %s and tenant_id = %s",
                                (who["id"], user.tenant_id, who["id"], user.tenant_id)).fetchone():
            raise HTTPException(409, "This person is already in your team, or has been asked to join")
        if not who:
            password = secrets.token_urlsafe(12)
            uid = conn.execute("insert into app_user (tenant_id, email, role, password_hash, must_change) values (%s, %s, %s, %s, true) returning id", (user.tenant_id, email, body.role, hash_password(password))).fetchone()["id"]
        elif who["tenant_id"] == user.tenant_id:  # someone coming back
            uid = who["id"]
            conn.execute("update app_user set active = true, role = %s where id = %s", (body.role, uid))
        else:  # they already sign in for another company: same login, no new password, and nothing opens until they say yes
            # shortcut: the owner still learns that this email has a login; with no email sending there is no way to hide it. Add email invites to close it.
            uid = who["id"]
            code = secrets.token_urlsafe(8)  # no email is checked, so the login may not be theirs: they prove it with a code the owner sends them
            conn.execute("insert into membership (user_id, tenant_id, role, accepted, join_code) values (%s, %s, %s, false, %s)", (uid, user.tenant_id, body.role, _hashed(code)))
        _months(conn, user, uid, body.role, body.months)
        audit(conn, user, "team.add", "user", uid, None, {"email": email, "role": body.role, "months": body.months})
    return {"user_id": uid, "email": email, "one_time_password": password, "join_code": code, "invited": who is not None and who["tenant_id"] != user.tenant_id}


def _member(conn, user: User, user_id: int) -> dict:
    _runs_team(conn, user)
    r = conn.execute("select m.*, u.tenant_id = m.tenant_id as home from team_member m join app_user u on u.id = m.user_id where m.user_id = %s and m.tenant_id = %s"
                     " union all select m.user_id, m.tenant_id, u.email, m.role, u.must_change, false from membership m join app_user u on u.id = m.user_id"
                     " where m.user_id = %s and m.tenant_id = %s and not m.accepted", (user_id, user.tenant_id, user_id, user.tenant_id)).fetchone()  # someone still asked to join can be changed or taken off too
    if not r:
        raise HTTPException(404, "No such person in your team")
    if r["user_id"] == user.id:
        raise HTTPException(409, "You cannot do this to yourself. Ask another owner")
    return r


class Role(BaseModel):
    role: ROLE
    months: list[Annotated[str, Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]] | None = Field(default=None, max_length=36)


@router.put("/api/team/{user_id}")
def change_role(user_id: int, body: Role, user: User = Depends(current_user)):
    with connect() as conn:
        m = _member(conn, user, user_id)
        if m["home"]:
            conn.execute("update app_user set role = %s where id = %s", (body.role, user_id))
        else:
            conn.execute("update membership set role = %s where user_id = %s and tenant_id = %s", (body.role, user_id, user.tenant_id))
        _months(conn, user, user_id, body.role, body.months)
        audit(conn, user, "team.role", "user", user_id, {"role": m["role"]}, {"role": body.role, "months": body.months})
    return {"user_id": user_id, "role": body.role}


@router.delete("/api/team/{user_id}")
def remove_person(user_id: int, user: User = Depends(current_user)):
    """Their access ends at once. What they did stays on the record under their name."""
    with connect() as conn:
        m = _member(conn, user, user_id)
        if m["home"]:
            conn.execute("update app_user set active = false where id = %s", (user_id,))
        else:
            conn.execute("delete from membership where user_id = %s and tenant_id = %s", (user_id, user.tenant_id))
        conn.execute("update work_item set assignee = null where tenant_id = %s and assignee = %s", (user.tenant_id, user_id))
        audit(conn, user, "team.remove", "user", user_id, {"email": m["email"], "role": m["role"]}, None)
    return {"removed": user_id}


@router.post("/api/team/{user_id}/password")
def new_password(user_id: int, user: User = Depends(current_user)):
    """A new one-time password for someone who is locked out. Refused where it would open more than this company."""
    with connect() as conn:
        m = _member(conn, user, user_id)
        if m["role"] == "owner" or not m["home"] or conn.execute("select 1 from membership where user_id = %s", (user_id,)).fetchone():
            raise HTTPException(409, "This login is an owner's or also opens another company, so its password cannot be reset from here")
        password = secrets.token_urlsafe(12)
        conn.execute("update app_user set password_hash = %s, must_change = true where id = %s", (hash_password(password), user_id))
        audit(conn, user, "team.password", "user", user_id)
    return {"email": m["email"], "one_time_password": password}


class Password(BaseModel):
    old: str = Field(max_length=200)
    new: str = Field(max_length=200)


@router.put("/api/password")
def own_password(body: Password, user: User = Depends(current_user)):
    new = good_password(body.new)
    with connect() as conn:
        if not check_password(body.old, conn.execute("select password_hash from app_user where id = %s", (user.id,)).fetchone()["password_hash"]):
            raise HTTPException(422, "The current password is not right")
        if new == body.old:
            raise HTTPException(422, "Choose a password different from the current one")
        conn.execute("update app_user set password_hash = %s, must_change = false where id = %s", (hash_password(new), user.id))
        audit(conn, user, "password.change", "user", user.id)
    return {"changed": True}


@router.get("/api/companies")
def companies(user: User = Depends(current_user)):
    """Every GST number this login can open, with its newest unfinished month and what is safe to claim in it."""
    out = []
    with connect() as conn:
        for c in conn.execute("select t.id, t.name, t.gstin, t.registration, m.role from team_member m join tenant t on t.id = m.tenant_id where m.user_id = %s order by t.name, t.id", (user.id,)).fetchall():
            mo = conn.execute("select id, period, status from month where tenant_id = %s order by status = 'approved', period desc limit 1", (c["id"],)).fetchone()
            mine = mo and c["role"] != "auditor"  # an auditor may be limited to some months, so no figures here
            safe = owner.summary(conn, c["id"], mo["period"], mo["status"] == "approved")["safe"] if mine and c["registration"] == "regular" else None
            open_ = mine and conn.execute("select count(*)::int as n from bill_state where tenant_id = %s and period = %s and needs_work and not rcm and (side = 'book' or status = 'only_on_portal')", (c["id"], mo["period"])).fetchone()["n"]
            out.append({"id": c["id"], "name": c["name"], "gstin": c["gstin"], "role": c["role"], "current": c["id"] == user.tenant_id, "period": mo and mo["period"], "status": mo and mo["status"], "safe": safe, "open": open_})
    return out


@router.get("/api/invites")
def invites(user: User = Depends(current_user)):
    """Companies that asked this login to join and are waiting for a yes or no."""
    with connect() as conn:
        return conn.execute("select t.id, t.name, t.gstin, m.role from membership m join tenant t on t.id = m.tenant_id where m.user_id = %s and not m.accepted order by t.name", (user.id,)).fetchall()


class Answer(BaseModel):
    accept: bool
    code: str = Field(default="", max_length=100)


@router.post("/api/invites/{tenant_id}")
def answer_invite(tenant_id: int, body: Answer, user: User = Depends(current_user)):
    with connect() as conn:
        m = conn.execute("select role, join_code from membership where user_id = %s and tenant_id = %s and not accepted for update", (user.id, tenant_id)).fetchone()
        if not m:
            raise HTTPException(404, "No such invitation")
        if body.accept:
            if not hmac.compare_digest(_hashed(body.code), m["join_code"] or ""):
                raise HTTPException(422, "That join code is not right. Ask the person who added you for it, or to add you again")
            conn.execute("update membership set accepted = true where user_id = %s and tenant_id = %s", (user.id, tenant_id))
        else:
            conn.execute("delete from auditor_month where user_id = %s and tenant_id = %s", (user.id, tenant_id))
            conn.execute("delete from membership where user_id = %s and tenant_id = %s", (user.id, tenant_id))
        audit(conn, User(user.id, tenant_id, user.email, m["role"]), "team.invite_accepted" if body.accept else "team.invite_declined", "user", user.id)
    return {"accepted": body.accept}


@router.post("/api/companies")
def add_number(body: Company, user: User = Depends(require("owner"))):
    with connect() as conn:
        tid, name, gstin = add_company(conn, body)
        conn.execute("insert into membership (user_id, tenant_id, role) values (%s, %s, 'owner')", (user.id, tid))
        audit(conn, User(user.id, tid, user.email, "owner"), "signup", "tenant", tid, None, {"business": name, "gstin": gstin})
    return {"id": tid, "name": name, "token": make_token(user.id, tid)}


@router.post("/api/companies/{tenant_id}/open")
def open_company(tenant_id: int, user: User = Depends(current_user)):
    with connect() as conn:
        if not conn.execute("select 1 from team_member where user_id = %s and tenant_id = %s", (user.id, tenant_id)).fetchone():
            raise HTTPException(404, "No such company")
    return {"token": make_token(user.id, tenant_id)}
