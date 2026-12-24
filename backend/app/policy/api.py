import base64
import io
import re
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from psycopg.types.json import Jsonb

from ..audit import audit
from ..auth import User, current_user, require
from ..db import connect
from ..law import store
from ..law.embed import EmbedderUnavailable
from ..intake.read import open_zip, part
from ..match.run import run_matching
from . import check, schema

router = APIRouter()
MAX_DOC_CHARS = 200_000


def _view(conn, user: User) -> dict:
    version, entries = check.current(conn, user.tenant_id)
    return {"version": version, "entries": entries, "questions": schema.public(), "checks": check.checks(conn, user.tenant_id, entries, date.today())}


@router.get("/api/policy")
def get_policy(user: User = Depends(current_user)):
    with connect() as conn:
        return _view(conn, user)


class Change(BaseModel):
    answers: dict
    reason: str


@router.put("/api/policy")
def put_policy(body: Change, user: User = Depends(require("approver"))):
    """An answer is saved even when it conflicts with the law: the conflict is shown next to it, not hidden by refusing to save."""
    if not body.reason.strip():
        raise HTTPException(422, "A change needs a reason")
    errors = schema.validate(body.answers)
    if errors:
        raise HTTPException(422, errors)
    with connect() as conn:
        version, entries = check.current(conn, user.tenant_id)
        new = {**entries, **body.answers}
        if new == entries:
            return {"version": version, "unchanged": True}
        conn.execute("insert into policy_version (tenant_id, version, entries, reason, changed_by, changed_role) values (%s,%s,%s,%s,%s,%s)",
                     (user.tenant_id, version + 1, Jsonb(new), body.reason.strip(), user.id, user.role))
        audit(conn, user, "policy.change", "policy", version + 1, {"version": version, "entries": entries}, {"version": version + 1, "entries": new, "reason": body.reason.strip()})
        if new.get("value_tolerance_rupees") != entries.get("value_tolerance_rupees"):
            run_matching(conn, user.tenant_id)
    return {"version": version + 1, "unchanged": False}


@router.get("/api/policy/versions")
def versions(user: User = Depends(current_user)):
    with connect() as conn:
        rows = conn.execute("select p.version, p.entries, p.reason, p.changed_role, p.changed_at, u.email from policy_version p left join app_user u on u.id = p.changed_by where p.tenant_id = %s order by p.version desc", (user.tenant_id,)).fetchall()
    older = {r["version"]: r["entries"] for r in rows}
    return [{"version": r["version"], "entries": r["entries"], "reason": r["reason"], "by": r["email"], "role": r["changed_role"], "at": r["changed_at"].isoformat(),
             "changed": sorted(k for k, v in r["entries"].items() if older.get(r["version"] - 1, {}).get(k) != v)} for r in rows]


class Doc(BaseModel):
    title: str
    text: str


MAX_FILE_BYTES = 10_000_000


def _file_text(name: str, data: bytes) -> str:
    ext = name.lower().rsplit(".", 1)[-1] if "." in name else ""
    try:
        if ext in ("txt", "md", "csv"):
            return data.decode("utf-8", "replace")
        if ext == "docx":
            xml = part(open_zip(data), "word/document.xml").decode("utf-8", "replace")
            return re.sub(r"[ \t]+", " ", re.sub(r"<[^<>]+>", "", re.sub(r"</w:p>", "\n", xml))).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
        if ext == "pdf":
            from pypdf import PdfReader
            return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages)
    except Exception:
        raise HTTPException(422, "That file could not be read. Check it is not damaged or password-protected.")
    raise HTTPException(422, "Upload a PDF, Word (.docx), text (.txt, .md) or CSV file.")


class FileDoc(BaseModel):
    name: str
    base64: str
    title: str = ""


@router.post("/api/policy/documents/file")
def upload_file(body: FileDoc, user: User = Depends(require("approver"))):
    data = base64.b64decode(body.base64, validate=False)
    if not data or len(data) > MAX_FILE_BYTES:
        raise HTTPException(422, "Choose a file of at most 10 MB")
    text = _file_text(body.name, data).strip()
    if not text:
        raise HTTPException(422, "No readable text in that file. Scanned pages need text recognition first, which is not supported yet.")
    return upload(Doc(title=body.title.strip() or body.name.rsplit(".", 1)[0], text=text), user)


@router.post("/api/policy/documents")
def upload(body: Doc, user: User = Depends(require("approver"))):
    title, text = body.title.strip(), body.text.strip()
    if not title or not text or len(text) > MAX_DOC_CHARS:
        raise HTTPException(422, f"A title and text of at most {MAX_DOC_CHARS} characters are needed")
    url = f"policy://tenant-{user.tenant_id}/{re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-') or 'document'}"
    with connect() as conn:
        try:
            out = store.ingest(conn, url=url, kind="policy", title=title, text=text, effective_from=date.today(), effective_to=None, tenant_id=user.tenant_id)
        except EmbedderUnavailable as e:
            raise HTTPException(503, str(e))
        if out["new"]:  # an updated document replaces the older one in the index; the old text stays stored
            if conn.execute("update source_doc set effective_to = %s where url = %s and tenant_id = %s and id <> %s and effective_to is null", (date.today() - timedelta(days=1), url, user.tenant_id, out["doc_id"])).rowcount:
                store.reindex(conn, "policy")
        audit(conn, user, "policy.document", "source_doc", out["doc_id"], None, {"title": title, "chunks": out["chunks"], "new": out["new"]})
    return out


@router.get("/api/policy/documents")
def documents(user: User = Depends(current_user)):
    with connect() as conn:
        rows = conn.execute("select id, title, url, fetched_at, effective_from, effective_to from source_doc where tenant_id = %s order by id", (user.tenant_id,)).fetchall()
    return [{"id": r["id"], "title": r["title"], "uploaded_at": r["fetched_at"].isoformat(), "current": r["effective_to"] is None} for r in rows]


class Q(BaseModel):
    query: str = Field(max_length=2000)
    k: int = 5


@router.post("/api/policy/search")
def search(body: Q, user: User = Depends(current_user)):
    if not 1 <= body.k <= 20:
        raise HTTPException(422, "k must be between 1 and 20")
    with connect() as conn:
        try:
            return {"hits": store.search(conn, body.query, date.today(), "hybrid", body.k, tenant_id=user.tenant_id)}
        except EmbedderUnavailable as e:
            raise HTTPException(503, str(e))
