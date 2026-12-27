"""Retrieval recall on the hand-written question set: hybrid against dense-only and sparse-only."""
from . import fixture, store
from .embed import get_embedder

MODES = ("hybrid", "dense", "sparse")
KS = (1, 5, 10)  # the ticket asks for 5 and 10; 1 is added because 5 and 10 saturate on a corpus this small


def load_fixture(conn, embedder=None) -> dict:
    """Loads the made-up statute (two versions with different effective windows). Returns {ref: {doc_key: chunk_id}}."""
    embedder = embedder or get_embedder()
    store.remove_fixtures(conn, embedder)
    for d in fixture.documents():
        store.ingest(conn, url=d["url"], kind="fixture", title=d["title"], text=d["text"], effective_from=d["from"], effective_to=d["to"], fixture=True, embedder=embedder)
    gold: dict = {}
    for r in conn.execute("select c.id, c.section_ref, d.effective_from from chunk c join source_doc d on d.id = c.doc_id where d.fixture").fetchall():
        gold.setdefault(r["section_ref"], []).append((r["effective_from"], r["id"]))
    return gold


def _gold_id(gold: dict, ref: str, as_of) -> int:
    from datetime import date
    cands = sorted(c for c in gold[ref] if c[0] <= as_of)
    return cands[-1][1]


def run(conn, embedder=None) -> dict:
    embedder = embedder or get_embedder()
    gold = load_fixture(conn, embedder)
    out = {"embedder": embedder.name, "standin": embedder.standin, "questions": len(fixture.QUESTIONS), "modes": {}}
    for mode in MODES:
        by_cat: dict = {}
        for cat, as_of, q, ref in fixture.QUESTIONS:
            want = _gold_id(gold, ref, as_of)
            ranked = [h["chunk_id"] for h in store.search(conn, q, as_of, mode, max(KS), embedder, fixture=True)]
            row = by_cat.setdefault(cat, {"n": 0, **{f"recall@{k}": 0 for k in KS}})
            row["n"] += 1
            for k in KS:
                row[f"recall@{k}"] += want in ranked[:k]
        allrow = {"n": sum(r["n"] for r in by_cat.values()), **{f"recall@{k}": sum(r[f"recall@{k}"] for r in by_cat.values()) for k in KS}}
        out["modes"][mode] = {"all": allrow, **by_cat}
    for m in out["modes"].values():
        for row in m.values():
            for k in KS:
                row[f"recall@{k}"] = round(row[f"recall@{k}"] / row["n"], 3)
    out["note"] = ("The statute is made up and small (31 sections, two versions), so these numbers show that the machinery works, not how well bge-m3 reads real law; recall at 5 and 10 saturates, and only recall at 1 separates the modes. The Hindi-English questions share their key nouns with the English text, so they are easier than real ones. "
                   + ("These figures come from the offline hashing stand-in, which matches words and word pieces, not meaning: they are NOT bge-m3 figures, and Hindi-English questions here only work where the words are shared." if embedder.standin else f"Measured with {embedder.name}."))
    return out
