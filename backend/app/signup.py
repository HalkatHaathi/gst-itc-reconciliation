"""A business owner makes their own account. No email check yet, so anyone can type any address or GSTIN.
shortcut: no email check, password reset or sign-up limit per visitor; add all three before this is open to the public internet."""
import re
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .audit import audit
from .auth import User, hash_password, make_token
from .db import connect
from .gstin import valid

router = APIRouter()


class Company(BaseModel):
    business: str = Field(min_length=2, max_length=120)
    gstin: str = Field(max_length=30)
    registration: Literal["regular", "composition"] = "regular"
    sells_exempt: bool | None = None  # sells anything with no GST on it; None means not answered


class SignUp(Company):
    email: str = Field(min_length=5, max_length=200)
    password: str = Field(max_length=200)


def clean_email(raw: str) -> str:
    email = raw.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, "Type a full email address")
    return email


def good_password(raw: str) -> str:
    if len(raw) < 12:
        raise HTTPException(422, "Use a password of at least 12 characters")
    return raw


def add_company(conn, body: Company) -> tuple[int, str, str]:
    """The company, its name as stored, and its GSTIN."""
    name, gstin = " ".join(body.business.split()), re.sub(r"\s", "", body.gstin).upper()
    if len(name) < 2:
        raise HTTPException(422, "Type your business name")
    if not valid(gstin):
        raise HTTPException(422, "That GSTIN does not look right. Copy it again from your GST certificate: it has 15 letters and numbers")
    conn.execute("select pg_advisory_xact_lock(hashtext('signup'))")  # two people at once must not both pass the checks below
    if conn.execute("select 1 from tenant where gstin = %s", (gstin,)).fetchone():
        raise HTTPException(409, "There is already an account for this GSTIN. Ask the person who made it for access")
    if conn.execute("select 1 from tenant where name = %s", (name,)).fetchone():
        name = f"{name} ({gstin})"  # two businesses may share a name
    tid = conn.execute("insert into tenant (name, gstin, registration, sells_exempt) values (%s, %s, %s, %s) returning id", (name, gstin, body.registration, body.sells_exempt)).fetchone()["id"]
    return tid, name, gstin


@router.post("/api/signup")
def signup(body: SignUp):
    email, password = clean_email(body.email), good_password(body.password)
    with connect() as conn:
        tid, name, gstin = add_company(conn, body)
        if conn.execute("select 1 from app_user where lower(email) = %s", (email,)).fetchone():
            raise HTTPException(409, "There is already an account with this email. Sign in instead")
        uid = conn.execute("insert into app_user (tenant_id, email, role, password_hash) values (%s, %s, 'owner', %s) returning id", (tid, email, hash_password(password))).fetchone()["id"]
        audit(conn, User(uid, tid, email, "owner"), "signup", "tenant", tid, None, {"business": name, "gstin": gstin})
    return {"token": make_token(uid), "role": "owner", "email": email}
