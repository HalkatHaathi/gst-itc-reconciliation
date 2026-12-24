"""Thin Qdrant REST client (dense and sparse named vectors, payload filters). The server requires an API key and listens on loopback only."""
import os

import httpx

NO_END = 3_652_059  # date.max.toordinal(): "no effective-to date"


def _client() -> httpx.Client:
    return httpx.Client(base_url=os.environ.get("QDRANT_URL", "http://qdrant:6333"), headers={"api-key": os.environ.get("QDRANT_API_KEY", "")}, timeout=30)


def collection(embedder_name: str, scope: str = "law") -> str:
    """One collection per scope (law, policy, fixture) and embedder. Kept apart so a rebuild of one never touches another."""
    return f"{os.environ.get('LAW_COLLECTION_PREFIX', 'law')}_{scope}_{embedder_name}"


def ensure(name: str, dim: int) -> None:
    with _client() as c:
        if c.get(f"/collections/{name}").status_code == 200:
            c.put(f"/collections/{name}/index", json={"field_name": "tenant_id", "field_schema": "integer"})
            return
        r = c.put(f"/collections/{name}", json={"vectors": {"dense": {"size": dim, "distance": "Cosine"}}, "sparse_vectors": {"sparse": {"modifier": "idf"}}})
        r.raise_for_status()
        for key, kind in (("from_ord", "integer"), ("to_ord", "integer"), ("fixture", "bool"), ("tenant_id", "integer")):
            c.put(f"/collections/{name}/index", json={"field_name": key, "field_schema": kind}).raise_for_status()


def drop(name: str) -> None:
    with _client() as c:
        c.delete(f"/collections/{name}")


def upsert(name: str, points: list[dict]) -> None:
    with _client() as c:
        c.put(f"/collections/{name}/points", params={"wait": "true"}, json={"points": points}).raise_for_status()


def delete(name: str, ids: list[int]) -> None:
    with _client() as c:
        c.post(f"/collections/{name}/points/delete", params={"wait": "true"}, json={"points": ids}).raise_for_status()


def window_filter(as_of_ord: int | None, fixture: bool, tenant_id: int = 0) -> dict:
    """Only chunks whose document was in force on the date asked about. Test fixtures and real documents never mix,
    and tenant 0 is the shared law corpus: a tenant's policy is reachable only with that tenant's id."""
    must = [{"key": "fixture", "match": {"value": fixture}}, {"key": "tenant_id", "match": {"value": tenant_id}}]
    if as_of_ord is not None:
        must += [{"key": "from_ord", "range": {"lte": as_of_ord}}, {"key": "to_ord", "range": {"gte": as_of_ord}}]
    return {"must": must}


def search(name: str, using: str, vec, as_of_ord: int | None, limit: int, fixture: bool = False, tenant_id: int = 0) -> list[dict]:
    query = list(vec.dense) if using == "dense" else {"indices": list(vec.sparse), "values": list(vec.sparse.values())}
    body = {"query": query, "using": using, "limit": limit, "with_payload": True, "filter": window_filter(as_of_ord, fixture, tenant_id)}
    with _client() as c:
        r = c.post(f"/collections/{name}/points/query", json=body)
        r.raise_for_status()
    return [{"id": p["id"], "score": p["score"], "payload": p.get("payload") or {}} for p in r.json()["result"]["points"]]


def fuse(rankings: list[list[dict]], k: int = 60) -> list[dict]:
    """Reciprocal rank fusion of ranked lists of hits."""
    score: dict = {}
    keep: dict = {}
    for ranking in rankings:
        for rank, h in enumerate(ranking, 1):
            score[h["id"]] = score.get(h["id"], 0.0) + 1.0 / (k + rank)
            keep[h["id"]] = h
    return [{**keep[i], "score": s} for i, s in sorted(score.items(), key=lambda x: -x[1])]


def retrieve(name: str, embedder, query: str, as_of_ord: int | None, mode: str, limit: int, fixture: bool = False, tenant_id: int = 0) -> list[dict]:
    vec = embedder.embed([query], query=True)[0]
    pool = max(limit * 3, 30)
    if mode == "dense":
        return search(name, "dense", vec, as_of_ord, limit, fixture, tenant_id)
    if mode == "sparse":
        return search(name, "sparse", vec, as_of_ord, limit, fixture, tenant_id) if vec.sparse else []
    parts = [search(name, "dense", vec, as_of_ord, pool, fixture, tenant_id)] + ([search(name, "sparse", vec, as_of_ord, pool, fixture, tenant_id)] if vec.sparse else [])
    return fuse(parts)[:limit]
