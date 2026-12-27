"""bge-m3 through OpenRouter, against a fake provider."""
import json
from datetime import date

import httpx
import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.eligibility import api as eligibility
from app.law import embed, store
from app.main import app


@pytest.fixture
def provider(monkeypatch):
    """Answers with the stand-in's vectors, padded. `state["status"]` makes it fail."""
    state = {"status": 200, "sent": [], "cut": 0}

    def handler(req):
        state["sent"].append((dict(req.headers), json.loads(req.content)))
        if state["status"] != 200:
            return httpx.Response(state["status"], text="secret detail")
        out = [{"index": i, "embedding": v.dense + [0.0] * 768} for i, v in enumerate(embed.Hashing().embed(state["sent"][-1][1]["input"]))]
        return httpx.Response(200, json={"data": out[::-1][state["cut"]:]})  # out of order on purpose
    monkeypatch.setattr(embed, "TRANSPORT", httpx.MockTransport(handler))
    monkeypatch.setattr(embed, "_cache", {})
    monkeypatch.setenv("EMBEDDER", "bge-m3-openrouter")
    monkeypatch.setenv("EMBEDDER_KEY", "k-test")
    return state


@pytest.fixture
def client(provider):
    with TestClient(app) as c:
        yield c
    provider["status"], provider["cut"] = 200, 0
    with connect() as conn:
        store.remove_policy(conn, 1)


def hdr(client, email="approver@a.test"):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def test_requests_are_batched_in_order_and_refuse_providers_that_keep_data(provider):
    texts = [f"valve number {i}" for i in range(70)]
    got = embed.get_embedder().embed(texts)
    plain = embed.Hashing().embed(texts)
    assert [len(b["input"]) for _, b in provider["sent"]] == [64, 6]
    assert [v.dense[:256] for v in got] == [v.dense for v in plain] and [v.sparse for v in got] == [v.sparse for v in plain]
    assert all(b["provider"] == {"data_collection": "deny", "zdr": True} and h["authorization"] == "Bearer k-test" for h, b in provider["sent"])


def test_a_missing_key_an_unknown_name_and_bad_answers_are_refused_plainly(provider, monkeypatch):
    e = embed.get_embedder()
    provider["status"] = 402
    with pytest.raises(embed.EmbedderUnavailable, match="402. Check EMBEDDER_KEY") as err:
        e.embed(["x"])
    assert "secret" not in str(err.value) and "k-test" not in str(err.value)
    provider["status"], provider["cut"] = 200, 1
    with pytest.raises(embed.EmbedderUnavailable, match="expected shape"):
        e.embed(["x", "y"])
    monkeypatch.setattr(embed, "_cache", {})
    monkeypatch.delenv("EMBEDDER_KEY")
    with pytest.raises(embed.EmbedderUnavailable, match="needs EMBEDDER_KEY"):
        embed.get_embedder()
    monkeypatch.setenv("EMBEDDER", "bge-m4")
    with pytest.raises(embed.EmbedderUnavailable, match="must be one of"):
        embed.get_embedder()


def test_policy_search_works_and_an_outage_costs_neither_the_document_nor_the_index(client, provider):
    h = hdr(client)
    find = lambda: [x["text"] for x in client.post("/api/policy/search", json={"query": "cement limit"}, headers=h).json()["hits"]]
    assert client.post("/api/policy/documents", json={"title": "Buying", "text": "The cement limit is ten bags."}, headers=h).status_code == 200
    assert find() == ["The cement limit is ten bags."]
    provider["status"] = 500
    assert client.post("/api/law/reindex", headers=hdr(client, "ca@a.test")).status_code == 503
    assert client.post("/api/policy/documents", json={"title": "Buying", "text": "The cement limit is twenty bags."}, headers=h).status_code == 503
    assert client.post("/api/policy/search", json={"query": "cement"}, headers=h).status_code == 503
    provider["status"] = 200
    assert find() == ["The cement limit is ten bags."]  # the old index survived, and the failed upload left nothing behind
    assert client.post("/api/policy/documents", json={"title": "Buying", "text": "The cement limit is twenty bags."}, headers=h).json()["new"] is True
    assert find() == ["The cement limit is twenty bags."]


def test_an_outage_leaves_the_eligibility_result_without_a_citation(client, provider):
    provider["status"] = 500
    with connect() as conn:
        cite, why = eligibility.cite(conn, next(k for k in eligibility.CATEGORIES if k != "NONE"), date(2026, 11, 30))
    assert cite is None and "not available" in why


def test_a_reply_draft_is_not_sent_out_when_no_model_would_check_it(client, provider, monkeypatch):
    from types import SimpleNamespace
    from app.notice import reply_api
    monkeypatch.delenv("APP_AI_KEY", raising=False)
    with connect() as conn:
        conn.execute("delete from model_slot where tenant_id = 1")
        assert reply_api._doubts(conn, SimpleNamespace(tenant_id=1), "We claimed 500 in excess.", []) == []
        conn.rollback()
    assert provider["sent"] == []
