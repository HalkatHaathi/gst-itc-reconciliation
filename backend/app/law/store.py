"""Corpus storage: documents and chunks in Postgres, vectors in Qdrant. Search filters by effective window before ranking."""
import hashlib
from datetime import date, datetime, timezone

from . import qdrant
from .chunk import chunk
from .embed import get_embedder


class UnresolvedCitation(Exception):
    def __init__(self, unresolved: list):
        super().__init__(f"{len(unresolved)} citation(s) do not resolve to a stored chunk")
        self.unresolved = unresolved


def _ord(d: date | None) -> int:
    return d.toordinal() if d else qdrant.NO_END


def ingest(conn, *, url: str, kind: str, title: str, text: str, effective_from: date, effective_to: date | None, fetched_at: datetime | None = None,
           fixture: bool = False, embedder=None, tenant_id: int | None = None) -> dict:
    """Snapshots a document, chunks it and indexes the chunks. The same url with the same text is stored once."""
    embedder = embedder or get_embedder()
    digest = hashlib.sha256(text.encode()).hexdigest()
    host = url.split("/")[2] if "://" in url else ""
    row = conn.execute("select id from source_doc where url = %s and content_hash = %s", (url, digest)).fetchone()  # urls of policy documents carry the tenant
    if row:
        return {"doc_id": row["id"], "chunks": 0, "new": False}
    doc_id = conn.execute(
        "insert into source_doc (url, host, kind, title, content_hash, text, fetched_at, effective_from, effective_to, fixture, tenant_id) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id",
        (url, host, kind, title, digest, text, fetched_at or datetime.now(timezone.utc), effective_from, effective_to, fixture, tenant_id)).fetchone()["id"]
    parts = chunk(text)
    rows = []
    for n, p in enumerate(parts):
        cid = conn.execute("insert into chunk (doc_id, ord, text, section_ref) values (%s,%s,%s,%s) returning id", (doc_id, n, p["text"], p["section_ref"])).fetchone()["id"]
        rows.append({"id": cid, "title": title, "text": p["text"], "section_ref": p["section_ref"], "doc_id": doc_id, "fixture": fixture, "tenant_id": tenant_id, "effective_from": effective_from, "effective_to": effective_to})
    _index(rows, embedder)
    return {"doc_id": doc_id, "chunks": len(parts), "new": True}


def scope_of(fixture: bool, tenant_id: int | None) -> str:
    return "fixture" if fixture else "policy" if tenant_id else "law"


def _embed(rows: list[dict], embedder) -> list:
    return embedder.embed([f"{r['title']}. " + (f"Section {r['section_ref']}. " if r["section_ref"] else "") + r["text"] for r in rows])


def _index(rows: list[dict], embedder, vecs: list | None = None) -> None:
    if not rows:
        return
    vecs = vecs or _embed(rows, embedder)
    name = qdrant.collection(embedder.name, scope_of(rows[0]["fixture"], rows[0]["tenant_id"]))
    qdrant.ensure(name, embedder.dim)
    qdrant.upsert(name, [{"id": r["id"], "vector": {"dense": v.dense, "sparse": {"indices": list(v.sparse), "values": list(v.sparse.values())}},
                          "payload": {"doc_id": r["doc_id"], "fixture": r["fixture"], "tenant_id": r["tenant_id"] or 0, "section_ref": r["section_ref"],
                                      "from_ord": _ord(r["effective_from"]), "to_ord": _ord(r["effective_to"])}} for r, v in zip(rows, vecs)])


def reindex(conn, scope: str, embedder=None) -> int:
    """Drops one collection and rebuilds it from the chunks in Postgres. Fixes drifted term statistics after many deletions,
    and is how a switch of embedder is carried out (run it again with the new EMBEDDER)."""
    embedder = embedder or get_embedder()
    where = {"law": "d.tenant_id is null and not d.fixture", "policy": "d.tenant_id is not null and d.effective_to is null and not d.fixture", "fixture": "d.fixture"}[scope]
    docs = conn.execute(f"select d.id, d.title, d.fixture, d.tenant_id, d.effective_from, d.effective_to from source_doc d where {where}").fetchall()
    rows = []
    for d in docs:
        rows += [{**c, "title": d["title"], "doc_id": d["id"], "fixture": d["fixture"], "tenant_id": d["tenant_id"], "effective_from": d["effective_from"], "effective_to": d["effective_to"]}
                 for c in conn.execute("select id, text, section_ref from chunk where doc_id = %s order by ord", (d["id"],)).fetchall()]
    vecs = _embed(rows, embedder) if rows else []  # before the drop: a failing embedder must not cost the old index
    qdrant.drop(qdrant.collection(embedder.name, scope))
    for i in range(0, len(rows), 200):
        _index(rows[i:i + 200], embedder, vecs[i:i + 200])
    return len(rows)


def remove_fixtures(conn, embedder=None) -> None:
    embedder = embedder or get_embedder()
    qdrant.drop(qdrant.collection(embedder.name, "fixture"))
    conn.execute("delete from chunk where doc_id in (select id from source_doc where fixture)")
    conn.execute("delete from source_doc where fixture")


def remove_policy(conn, tenant_id: int, embedder=None) -> None:
    embedder = embedder or get_embedder()
    conn.execute("delete from source_doc where tenant_id = %s", (tenant_id,))
    reindex(conn, "policy", embedder)


def search(conn, query: str, as_of: date | None = None, mode: str = "hybrid", k: int = 10, embedder=None, fixture: bool = False, tenant_id: int = 0) -> list[dict]:
    embedder = embedder or get_embedder()
    name = qdrant.collection(embedder.name, scope_of(fixture, tenant_id))
    try:
        hits = qdrant.retrieve(name, embedder, query, _ord(as_of) if as_of else None, mode, k, fixture, tenant_id)
    except Exception as e:  # the collection does not exist until something is indexed
        if getattr(getattr(e, "response", None), "status_code", None) == 404:
            return []
        raise
    rows = {r["id"]: r for r in conn.execute(
        "select c.id, c.text, c.section_ref, c.doc_id, d.title, d.url, d.effective_from, d.effective_to, d.fetched_at, d.tenant_id from chunk c join source_doc d on d.id = c.doc_id where c.id = any(%s)",
        ([h["id"] for h in hits],)).fetchall()}
    return [{"chunk_id": h["id"], "score": h["score"], "text": rows[h["id"]]["text"], "section_ref": rows[h["id"]]["section_ref"], "doc_id": rows[h["id"]]["doc_id"],
             "source": "company policy" if tenant_id else "law", "title": rows[h["id"]]["title"], "url": rows[h["id"]]["url"], "effective_from": rows[h["id"]]["effective_from"].isoformat(),
             "effective_to": rows[h["id"]]["effective_to"].isoformat() if rows[h["id"]]["effective_to"] else None, "fetched_at": rows[h["id"]]["fetched_at"].isoformat()}
            for h in hits if h["id"] in rows and (rows[h["id"]]["tenant_id"] or 0) == tenant_id]


def verify_citations(conn, citations: list[dict], as_of: date | None = None, tenant_id: int = 0) -> dict:
    """Each citation is {"chunk_id", optional "quote"}. Unresolved (no such chunk, or the quote is not in it) is a hard failure;
    a chunk whose document was not in force on `as_of` is reported as stale."""
    unresolved, stale, ok = [], [], 0
    for c in citations:
        cid = c.get("chunk_id")
        row = conn.execute("select c.text, d.effective_from, d.effective_to from chunk c join source_doc d on d.id = c.doc_id where c.id = %s and coalesce(d.tenant_id, 0) = %s", (cid, tenant_id)).fetchone() if isinstance(cid, int) else None
        if not row:
            unresolved.append({"chunk_id": cid, "reason": "No stored chunk has this id"})
            continue
        quote = c.get("quote")
        if quote and " ".join(quote.split()) not in " ".join(row["text"].split()):
            unresolved.append({"chunk_id": cid, "reason": "The quoted text is not in this chunk"})
            continue
        ok += 1
        if as_of and not (row["effective_from"] <= as_of and (row["effective_to"] is None or as_of <= row["effective_to"])):
            stale.append({"chunk_id": cid, "reason": f"This document was in force {row['effective_from']} to {row['effective_to'] or 'now'}, not on {as_of}"})
    return {"ok": not unresolved, "resolved": ok, "unresolved": unresolved, "stale": stale}


def require_citations(conn, citations: list[dict], as_of: date | None = None, tenant_id: int = 0) -> dict:
    out = verify_citations(conn, citations, as_of, tenant_id)
    if out["unresolved"]:
        raise UnresolvedCitation(out["unresolved"])
    return out
