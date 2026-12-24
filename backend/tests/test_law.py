from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.law import chunk as chunker, embed, evalset, fetch, fixture, store
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def gold(client):
    with connect() as conn:
        g = evalset.load_fixture(conn)
    yield g
    with connect() as conn:
        store.remove_fixtures(conn)


def hdr(client, email):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


# ---- chunking and embedding ----

def test_chunks_keep_the_section_they_sit_under():
    text = "Section 16(4). Window\n\nFirst part.\n\nSection 17 (5). Barred\n\nSecond part."
    out = chunker.chunk(text)
    assert [c["section_ref"] for c in out] == ["16(4)", "17(5)"] and "First part." in out[0]["text"]


def test_a_very_long_block_is_split_under_the_size_limit():
    out = chunker.chunk("Section 9. " + "word " * 1000)
    assert len(out) > 1 and all(len(c["text"]) <= chunker.MAX_CHARS for c in out)


def test_section_numbers_are_written_one_way_before_matching():
    assert embed.tokens("Section 16 (4)") == embed.tokens("section 16(4)")


def test_the_offline_embedder_is_deterministic_and_says_what_it_is():
    e = embed.Hashing()
    a, b = e.embed(["flange levy"])[0], e.embed(["flange levy"])[0]
    assert a.dense == b.dense and a.sparse == b.sparse and e.standin is True and len(a.dense) == e.dim


def test_bge_m3_is_refused_clearly_when_it_is_not_installed(monkeypatch):
    monkeypatch.setenv("EMBEDDER", "bge-m3")
    embed._cache.clear()
    with pytest.raises(embed.EmbedderUnavailable, match="FlagEmbedding"):
        embed.get_embedder()
    embed._cache.clear()


def test_rank_fusion_rewards_a_hit_both_lists_found():
    a = [{"id": 1}, {"id": 2}, {"id": 3}]
    b = [{"id": 3}, {"id": 4}]
    from app.law.qdrant import fuse
    assert fuse([a, b])[0]["id"] == 3


# ---- effective windows ----

def test_fixture_documents_never_appear_in_ordinary_searches(client, gold):
    with connect() as conn:
        assert store.search(conn, "Section 9(4) flange levy", None, "hybrid", 5) == []
    h = hdr(client, "executive@a.test")
    assert client.post("/api/law/search", json={"query": "flange levy"}, headers=h).json()["hits"] == []


def test_the_window_filter_applies_before_ranking(client, gold):
    with connect() as conn:
        old = store.search(conn, "Section 16(4) valve return days", date(2022, 6, 1), "hybrid", 10, fixture=True)
        new = store.search(conn, "Section 16(4) valve return days", date(2024, 6, 1), "hybrid", 10, fixture=True)
    assert old and new
    assert all(h["effective_to"] == "2023-03-31" for h in old) and all(h["effective_to"] is None for h in new)
    assert "seven days" in next(h for h in old if h["section_ref"] == "16(4)")["text"]
    assert "ten days" in next(h for h in new if h["section_ref"] == "16(4)")["text"]


def test_a_date_before_every_document_finds_nothing(client, gold):
    with connect() as conn:
        assert store.search(conn, "valve return", date(2010, 1, 1), "hybrid", 5, fixture=True) == []


# ---- recall report ----

def test_recall_is_reported_per_mode_and_category_at_5_and_10(client, gold):
    with connect() as conn:
        rep = evalset.run(conn)
    assert rep["standin"] is True and "NOT bge-m3" in rep["note"]
    assert set(rep["modes"]) == {"hybrid", "dense", "sparse"}
    for m in rep["modes"].values():
        assert set(m) == {"all", "en", "hi-en", "section"} and {"recall@1", "recall@5", "recall@10", "n"} <= set(m["all"])
    assert rep["modes"]["hybrid"]["all"]["n"] == len(fixture.QUESTIONS)
    # exact section numbers are what the sparse side is for
    assert rep["modes"]["hybrid"]["section"]["recall@5"] >= 0.9
    assert rep["modes"]["hybrid"]["all"]["recall@10"] >= rep["modes"]["dense"]["all"]["recall@10"] - 0.05


def test_the_eval_endpoint_is_for_approver_or_ca_and_reports_the_standin(client, gold):
    assert client.post("/api/law/eval", headers=hdr(client, "executive@a.test")).status_code == 403
    r = client.post("/api/law/eval", headers=hdr(client, "ca@a.test"))
    assert r.status_code == 200 and r.json()["standin"] is True


# ---- citations ----

def test_a_citation_that_resolves_passes_and_one_that_does_not_is_a_hard_failure(client, gold):
    with connect() as conn:
        hit = store.search(conn, "Section 9(4) flange levy", date(2024, 6, 1), "hybrid", 3, fixture=True)[0]
        ok = store.verify_citations(conn, [{"chunk_id": hit["chunk_id"], "quote": "flange levy is charged"}])
        assert ok["ok"] and ok["resolved"] == 1
        with pytest.raises(store.UnresolvedCitation):
            store.require_citations(conn, [{"chunk_id": 999999999}])
        with pytest.raises(store.UnresolvedCitation):
            store.require_citations(conn, [{"chunk_id": hit["chunk_id"], "quote": "this sentence is not in the chunk"}])
        assert not store.verify_citations(conn, [{"chunk_id": "7; drop table chunk"}])["ok"]


def test_a_citation_to_a_document_not_in_force_is_flagged_stale(client, gold):
    with connect() as conn:
        old = store.search(conn, "Section 16(4) valve return", date(2022, 6, 1), "hybrid", 3, fixture=True)[0]
        out = store.verify_citations(conn, [{"chunk_id": old["chunk_id"]}], as_of=date(2024, 6, 1))
    assert out["ok"] and out["stale"] and "in force" in out["stale"][0]["reason"]


def test_the_citation_endpoint_answers_422_for_an_unresolved_one(client, gold):
    h = hdr(client, "executive@a.test")
    assert client.post("/api/law/check-citations", json={"citations": [{"chunk_id": 999999999}]}, headers=h).status_code == 422
    with connect() as conn:
        cid = store.search(conn, "Section 3 registration", None, "hybrid", 1, fixture=True)[0]["chunk_id"]
    assert client.post("/api/law/check-citations", json={"citations": [{"chunk_id": cid}]}, headers=h).status_code == 200


def test_ingesting_the_same_text_twice_stores_it_once(client, gold):
    d = fixture.documents()[0]
    with connect() as conn:
        again = store.ingest(conn, url=d["url"], kind="fixture", title=d["title"], text=d["text"], effective_from=d["from"], effective_to=d["to"], fixture=True)
    assert again["new"] is False


# ---- polite fetching ----

ROBOTS_OK = "User-agent: *\nAllow: /\n"
PAGE = "<html><body><h1>Circular</h1><p>Section 9. A rule about widgets.</p><script>x()</script></body></html>"


def mock(routes: dict):
    calls = []

    def handler(req: httpx.Request):
        calls.append(str(req.url))
        status, body, ctype = routes.get(req.url.path, (404, "", "text/plain"))
        return httpx.Response(status, text=body, headers={"content-type": ctype})
    return httpx.MockTransport(handler), calls


@pytest.fixture
def polite(monkeypatch):
    monkeypatch.setattr(fetch, "PAUSE_SECONDS", 0)
    monkeypatch.setattr(fetch.guard, "resolve", lambda host: ["93.184.216.34"])
    with connect() as conn:
        conn.execute("delete from fetch_log")
        conn.execute("delete from source_doc where kind = 'circular-test'")
    yield
    with connect() as conn:
        conn.execute("delete from source_doc where kind = 'circular-test'")
        conn.execute("delete from fetch_log")
        store.reindex(conn, "law")


URL = "https://www.cbic-gst.gov.in/circulars/c1.html"


def go(**kw):
    with connect() as conn:
        return fetch.fetch(conn, URL, "circular-test", date(2025, 1, 1), **kw)


def test_only_official_https_addresses_are_fetched(polite):
    with connect() as conn:
        for bad in ("https://example.com/law", "http://www.cbic-gst.gov.in/x", "https://cbic-gst.gov.in.evil.test/x", "https://127.0.0.1/x"):
            with pytest.raises(fetch.Refused):
                fetch.fetch(conn, bad, "circular-test", date(2025, 1, 1))


def test_a_fetch_reads_robots_first_then_stores_text_and_chunks(polite):
    fetch.TRANSPORT, calls = mock({"/robots.txt": (200, ROBOTS_OK, "text/plain"), "/circulars/c1.html": (200, PAGE, "text/html")})
    try:
        out = go()
    finally:
        fetch.TRANSPORT = None
    assert calls[0].endswith("/robots.txt") and calls[1].endswith("/c1.html") and out["chunks"] >= 1 and out["cached"] is False
    with connect() as conn:
        row = conn.execute("select text, fetched_at, host from source_doc where id = %s", (out["doc_id"],)).fetchone()
    assert "A rule about widgets" in row["text"] and "x()" not in row["text"] and row["host"] == "www.cbic-gst.gov.in"


def test_robots_that_disallow_stop_the_fetch(polite):
    fetch.TRANSPORT, calls = mock({"/robots.txt": (200, "User-agent: *\nDisallow: /circulars/\n", "text/plain"), "/circulars/c1.html": (200, PAGE, "text/html")})
    try:
        with pytest.raises(fetch.Refused, match="robots"):
            go()
    finally:
        fetch.TRANSPORT = None
    assert not any(c.endswith("c1.html") for c in calls)


def test_a_second_fetch_uses_the_stored_copy_and_a_too_soon_one_is_refused(polite):
    fetch.TRANSPORT, calls = mock({"/robots.txt": (200, ROBOTS_OK, "text/plain"), "/circulars/c1.html": (200, PAGE, "text/html")})
    try:
        first = go()
        n = len(calls)
        again = go()
        assert again["cached"] is True and again["doc_id"] == first["doc_id"] and len(calls) == n
        with connect() as conn:
            with pytest.raises(fetch.Refused, match="seconds ago") as e:
                fetch.fetch(conn, "https://www.cbic-gst.gov.in/circulars/other.html", "circular-test", date(2025, 1, 1))
        assert e.value.status == 429
    finally:
        fetch.TRANSPORT = None


def test_a_redirect_off_the_official_list_is_not_followed(polite):
    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS_OK)
        return httpx.Response(302, headers={"location": "https://evil.test/law"})
    fetch.TRANSPORT = httpx.MockTransport(handler)
    try:
        with pytest.raises(fetch.Refused, match="Redirected away"):
            go()
    finally:
        fetch.TRANSPORT = None


def test_unsupported_types_and_server_errors_are_refused(polite):
    for routes, why in (({"/robots.txt": (200, ROBOTS_OK, "text/plain"), "/circulars/c1.html": (200, "%PDF", "application/pdf")}, "not supported"),
                        ({"/robots.txt": (503, "", "text/plain")}, "robots.txt could not be read")):
        fetch.TRANSPORT, _ = mock(routes)
        try:
            with connect() as conn:
                conn.execute("delete from fetch_log")
            with pytest.raises(fetch.Refused, match=why):
                go()
        finally:
            fetch.TRANSPORT = None


def test_the_fetch_endpoint_is_for_a_ca_only_and_is_audited(client, polite):
    body = {"url": URL, "kind": "circular-test", "effective_from": "2025-01-01"}
    assert client.post("/api/law/fetch", json=body, headers=hdr(client, "approver@a.test")).status_code == 403
    assert client.post("/api/law/fetch", json={**body, "url": "https://example.com/x"}, headers=hdr(client, "ca@a.test")).status_code == 400
    fetch.TRANSPORT, _ = mock({"/robots.txt": (200, ROBOTS_OK, "text/plain"), "/circulars/c1.html": (200, PAGE, "text/html")})
    try:
        ca = hdr(client, "ca@a.test")
        assert client.post("/api/law/fetch", json=body, headers=ca).status_code == 200
        ev = [e for e in client.get("/api/audit", headers=ca).json() if e["action"] == "law.fetch"]
        assert ev and ev[0]["role"] == "ca"
    finally:
        fetch.TRANSPORT = None


def test_the_fetcher_is_low_frequency_by_construction():
    assert fetch.MIN_INTERVAL_SECONDS >= 60 and fetch.PAUSE_SECONDS >= 1 and fetch.CACHE_DAYS >= 1
    assert "robots" in Path(fetch.__file__).read_text()
