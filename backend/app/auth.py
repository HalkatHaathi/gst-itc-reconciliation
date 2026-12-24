import base64
import hashlib
import hmac
import json
import os
import re
import time
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, Request

from .db import connect

SECRET = os.environ["SECRET_KEY"].encode()
if len(SECRET) < 32 or SECRET == b"dev-only-change-me":  # anyone who knows it can sign in as anyone
    raise RuntimeError("SECRET_KEY must be your own random value of at least 32 characters: openssl rand -hex 32")
TOKEN_SECONDS = 8 * 3600


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    return f"{salt.hex()}:{_scrypt(password, salt).hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, digest = stored.split(":")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)).hex(), digest)


def make_token(user_id: int, tenant_id: int | None = None) -> str:
    """tenant_id is the company the person is working in; without one it is the company they were added to first."""
    body = base64.urlsafe_b64encode(json.dumps({"uid": user_id, "tid": tenant_id, "exp": int(time.time()) + TOKEN_SECONDS}).encode()).decode()
    return f"{body}.{hmac.new(SECRET, body.encode(), hashlib.sha256).hexdigest()}"


def _read_token(token: str) -> tuple[int, int | None]:
    body, _, sig = token.partition(".")
    if not hmac.compare_digest(hmac.new(SECRET, body.encode(), hashlib.sha256).hexdigest(), sig):
        raise ValueError("bad signature")
    data = json.loads(base64.urlsafe_b64decode(body))
    if data["exp"] < time.time():
        raise ValueError("expired")
    return data["uid"], data.get("tid")


@dataclass
class User:
    id: int
    tenant_id: int
    email: str
    role: str


def member(conn, user_id: int, tenant_id: int | None = None) -> dict | None:
    """Their place in one company: the one asked for, else the one they were added to first, else any other still open to them."""
    return conn.execute("select m.* from team_member m join app_user u on u.id = m.user_id where m.user_id = %s and (m.tenant_id = %s or %s::int is null)"
                        " order by m.tenant_id = u.tenant_id desc, m.tenant_id limit 1", (user_id, tenant_id, tenant_id)).fetchone()


OWN_PASSWORD_FIRST = ("/api/me", "/api/password")


def auditor_months(conn, user_id: int, tenant_id: int) -> list[str] | None:
    """The months an auditor may see, or None for every month."""
    rows = [r["period"] for r in conn.execute("select period from auditor_month where user_id = %s and tenant_id = %s", (user_id, tenant_id)).fetchall()]
    return rows or None


def current_user(request: Request, authorization: str | None = Header(None)) -> User:
    unauthorised = HTTPException(401, "Sign in required")
    if not authorization or not authorization.startswith("Bearer "):
        raise unauthorised
    try:
        uid, tid = _read_token(authorization[7:])
    except (ValueError, KeyError):
        raise unauthorised
    # Read from the database every time so a changed role or removed user takes effect at once.
    path = request.scope["path"]  # not request.url.path, which an attacker's Host header can rewrite
    with connect() as conn:
        row = member(conn, uid, tid)
        if row and row["role"] == "auditor":
            if request.method not in ("GET", "HEAD") and path not in OWN_PASSWORD_FIRST and not re.fullmatch(r"/api/(companies/\d+/open|invites/\d+)", path):
                raise HTTPException(403, "An auditor can look at everything here but change nothing")
            month_id = request.path_params.get("month_id")  # as routed: "+10" and "1_0" also mean a number to the handler
            seen = auditor_months(conn, row["user_id"], row["tenant_id"])
            # shortcut: limits month pages and the month list only; notices and the history log show every month, narrow them if auditors ask
            if month_id is not None and seen is not None and (not re.fullmatch(r"[0-9]+", month_id) or not conn.execute("select 1 from month where id = %s and period = any(%s)", (int(month_id), seen)).fetchone()):
                raise HTTPException(404, "No such month")
    if not row:
        raise unauthorised
    if row["must_change"] and path not in OWN_PASSWORD_FIRST:
        raise HTTPException(428, "Choose your own password first")
    return User(row["user_id"], row["tenant_id"], row["email"], row["role"])


def allowed(user: User, *roles: str) -> bool:
    """An owner working alone does everything the accounts executive and the approver do. Work reserved for a CA stays with a CA."""
    return user.role in roles or (user.role == "owner" and bool({"executive", "approver"} & set(roles)))


def require(*roles: str):
    def check(user: User = Depends(current_user)) -> User:
        if not allowed(user, *roles):
            raise HTTPException(403, "Your role cannot do this")
        return user

    return check
