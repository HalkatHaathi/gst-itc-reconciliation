from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..audit import audit
from ..auth import User, current_user, require
from ..db import connect
from . import evalset, fetch, store
from .embed import EmbedderUnavailable

router = APIRouter()


class Q(BaseModel):
    query: str = Field(max_length=2000)
    as_of: date | None = None
    mode: str = "hybrid"
    k: int = 5


@router.post("/api/law/search")
def search(body: Q, user: User = Depends(current_user)):
    if body.mode not in evalset.MODES or not 1 <= body.k <= 20:
        raise HTTPException(422, "mode must be hybrid, dense or sparse, and k between 1 and 20")
    with connect() as conn:
        try:
            return {"hits": store.search(conn, body.query, body.as_of, body.mode, body.k)}
        except EmbedderUnavailable as e:
            raise HTTPException(503, str(e))


class Cites(BaseModel):
    citations: list[dict]
    as_of: date | None = None


@router.post("/api/law/check-citations")
def check(body: Cites, user: User = Depends(current_user)):
    with connect() as conn:
        out = store.verify_citations(conn, body.citations, body.as_of)
    if out["unresolved"]:
        raise HTTPException(422, out)
    return out


class Fetch(BaseModel):
    url: str
    kind: str
    title: str | None = None
    effective_from: date
    effective_to: date | None = None


@router.post("/api/law/fetch")
def fetch_doc(body: Fetch, user: User = Depends(require("ca"))):
    with connect() as conn:
        try:
            out = fetch.fetch(conn, body.url, body.kind, body.effective_from, body.effective_to, body.title)
        except fetch.Refused as e:
            raise HTTPException(e.status, str(e))
        except EmbedderUnavailable as e:
            raise HTTPException(503, str(e))
        audit(conn, user, "law.fetch", "source_doc", out["doc_id"], None, {"url": body.url, "cached": out["cached"], "chunks": out["chunks"]})
    return out


@router.get("/api/law/documents")
def documents(user: User = Depends(current_user)):
    with connect() as conn:
        rows = conn.execute("select d.id, d.url, d.title, d.kind, d.fetched_at, d.effective_from, d.effective_to, d.fixture, (select count(*) from chunk c where c.doc_id = d.id) as chunks from source_doc d where d.tenant_id is null order by d.id").fetchall()
    return [{**r, "fetched_at": r["fetched_at"].isoformat(), "effective_from": r["effective_from"].isoformat(), "effective_to": r["effective_to"].isoformat() if r["effective_to"] else None} for r in rows]


@router.post("/api/law/eval")
def run_eval(user: User = Depends(require("approver", "ca"))):
    """Loads the made-up fixture statute and measures retrieval on it. The fixture is kept out of real searches by its own flag only in the listing; it is not law."""
    with connect() as conn:
        try:
            return evalset.run(conn)
        except EmbedderUnavailable as e:
            raise HTTPException(503, str(e))


@router.post("/api/law/reindex")
def reindex(user: User = Depends(require("ca"))):
    """Rebuilds the law and policy indexes from Postgres: after switching embedder, or if scores look wrong."""
    with connect() as conn:
        try:
            out = {"law": store.reindex(conn, "law"), "policy": store.reindex(conn, "policy")}
        except EmbedderUnavailable as e:
            raise HTTPException(503, str(e))
        audit(conn, user, "law.reindex", "index", "law", None, out)
    return out
