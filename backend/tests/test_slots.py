import json
import logging

import httpx
import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.main import app
from app.slots import guard, llm

KEY = "sk-test-SECRET-1234567890"
GOOD = {"provider": "openai", "model": "gpt-test", "api_key": KEY}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def clean(client, monkeypatch):
    monkeypatch.setattr(guard, "resolve", lambda host: ["93.184.216.34"])  # a public address, so no test needs DNS
    monkeypatch.delenv("ALLOW_PRIVATE_BASE_URL", raising=False)
    with connect() as conn:
        conn.execute("delete from slot_call")
        conn.execute("delete from model_slot")
    yield
    llm.TRANSPORT = None
    with connect() as conn:
        conn.execute("delete from slot_call")
        conn.execute("delete from model_slot")


def hdr(client, email):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def fake(reply_for=None, status=200, seen=None):
    """A provider stand-in. reply_for(kind, body) returns the model's text; kind is 'text' or 'image'."""
    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        if seen is not None:
            seen.append((str(req.url), dict(req.headers), body))
        if status != 200:
            return httpx.Response(status, json={"error": {"message": f"bad key {req.headers.get('authorization', '')}"}})
        msgs = body["messages"]
        has_image = any(isinstance(m["content"], list) and any(p.get("type") in ("image_url", "image") for p in m["content"]) for m in msgs)
        text = (reply_for or default_reply)("image" if has_image else "text", body)
        if "anthropic" in str(req.url):
            return httpx.Response(200, json={"model": body["model"] + "-20260101", "content": [{"type": "text", "text": text}]})
        return httpx.Response(200, json={"model": body["model"] + "-v2", "choices": [{"message": {"content": text}}]})
    return httpx.MockTransport(handler)


def default_reply(kind, body):
    return '{"colour": "red"}' if kind == "image" else '{"ok": true, "n": 7}'


# ---- guard ----

@pytest.mark.parametrize("url", ["http://10.0.0.5/v1", "https://127.0.0.1/v1", "https://169.254.169.254/latest", "https://[::1]/v1", "https://192.168.1.1/v1"])
def test_private_loopback_and_link_local_addresses_are_refused(url):
    with pytest.raises(guard.Refused):
        guard.check_url(url)


def test_a_hostname_that_resolves_to_a_private_address_is_refused(monkeypatch):
    monkeypatch.setattr(guard, "resolve", lambda host: ["10.1.2.3"])
    with pytest.raises(guard.Refused):
        guard.check_url("https://looks-public.example/v1")


def test_plain_http_and_credentials_in_the_url_are_refused():
    for url in ("http://example.com/v1", "https://user:pw@example.com/v1", "ftp://example.com"):
        with pytest.raises(guard.Refused):
            guard.check_url(url)


def test_the_development_flag_allows_private_addresses(monkeypatch):
    monkeypatch.setenv("ALLOW_PRIVATE_BASE_URL", "1")
    guard.check_url("http://127.0.0.1:11434/v1")


# ---- saving, capability check, enabling ----

def test_saving_runs_a_capability_check_and_a_passing_slot_can_be_enabled(client):
    llm.TRANSPORT = fake()
    h = hdr(client, "approver@a.test")
    r = client.put("/api/model-slots/strong", json=GOOD, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["capability_ok"] is True and r.json()["enabled"] is False
    assert client.post("/api/model-slots/strong/enable", headers=h).json()["enabled"] is True


def test_a_failing_slot_cannot_be_enabled(client):
    llm.TRANSPORT = fake(reply_for=lambda kind, body: "I am not JSON")
    h = hdr(client, "approver@a.test")
    r = client.put("/api/model-slots/small", json=GOOD, headers=h).json()
    assert r["capability_ok"] is False and r["capability_detail"]
    assert client.post("/api/model-slots/small/enable", headers=h).status_code == 409


def test_a_provider_error_fails_the_check_and_does_not_leak_the_key(client):
    llm.TRANSPORT = fake(status=401)
    r = client.put("/api/model-slots/strong", json=GOOD, headers=hdr(client, "approver@a.test")).json()
    assert r["capability_ok"] is False and KEY not in json.dumps(r)


def test_vision_is_checked_with_an_image_and_a_model_that_cannot_see_fails(client):
    seen = []
    llm.TRANSPORT = fake(seen=seen)
    h = hdr(client, "approver@a.test")
    assert client.put("/api/model-slots/vision", json=GOOD, headers=h).json()["capability_ok"] is True
    assert any("image_url" in json.dumps(b) for _, _, b in seen)
    llm.TRANSPORT = fake(reply_for=lambda kind, body: '{"colour": "I cannot see images"}')
    assert client.put("/api/model-slots/vision", json=GOOD, headers=h).json()["capability_ok"] is False


def test_anthropic_and_compatible_endpoints_are_called_in_their_own_format(client):
    seen = []
    llm.TRANSPORT = fake(seen=seen)
    h = hdr(client, "approver@a.test")
    assert client.put("/api/model-slots/strong", json={"provider": "anthropic", "model": "claude-x", "api_key": KEY}, headers=h).json()["capability_ok"] is True
    url, headers, _ = seen[-1]
    assert url == "https://api.anthropic.com/v1/messages" and headers["x-api-key"] == KEY
    assert client.put("/api/model-slots/small", json={"provider": "compatible", "base_url": "https://llm.example.com/v1", "model": "m", "api_key": KEY}, headers=h).json()["capability_ok"] is True
    assert seen[-1][0] == "https://llm.example.com/v1/chat/completions"
    assert client.put("/api/model-slots/small", json={"provider": "compatible", "model": "m", "api_key": KEY}, headers=h).status_code == 422  # needs a base URL


def test_a_private_base_url_is_refused_on_save(client):
    llm.TRANSPORT = fake()
    r = client.put("/api/model-slots/strong", json={**GOOD, "provider": "compatible", "base_url": "https://169.254.169.254/v1"}, headers=hdr(client, "approver@a.test"))
    assert r.status_code == 400 and "private" in r.json()["detail"].lower()
    with connect() as conn:
        assert conn.execute("select count(*) as n from model_slot").fetchone()["n"] == 0


def test_a_redirect_is_not_followed(client):
    llm.TRANSPORT = httpx.MockTransport(lambda req: httpx.Response(302, headers={"location": "http://169.254.169.254/"}))
    r = client.put("/api/model-slots/strong", json=GOOD, headers=hdr(client, "approver@a.test")).json()
    assert r["capability_ok"] is False


# ---- keys ----

def test_the_key_is_encrypted_at_rest_and_never_returned_or_logged(client, caplog):
    llm.TRANSPORT = fake()
    h = hdr(client, "approver@a.test")
    with caplog.at_level(logging.DEBUG):
        saved = client.put("/api/model-slots/strong", json=GOOD, headers=h)
        listed = client.get("/api/model-slots", headers=h)
        audit = client.get("/api/audit", headers=h)
    for text in (saved.text, listed.text, audit.text, caplog.text):
        assert KEY not in text
    assert listed.json()[0]["key_set"] is True and "api_key" not in listed.text and "key_cipher" not in listed.text
    with connect() as conn:
        cipher = conn.execute("select key_cipher from model_slot where slot = 'strong'").fetchone()["key_cipher"]
    assert KEY not in cipher and llm.decrypt(cipher) == KEY


def test_changing_the_provider_url_or_model_needs_the_key_again(client):
    llm.TRANSPORT = fake()
    h = hdr(client, "approver@a.test")
    client.put("/api/model-slots/strong", json=GOOD, headers=h)
    same = client.put("/api/model-slots/strong", json={"provider": "openai", "model": "gpt-test"}, headers=h)
    assert same.status_code == 200 and same.json()["key_set"] is True  # nothing that receives the key changed
    moved = client.put("/api/model-slots/strong", json={"provider": "openrouter", "model": "gpt-test"}, headers=h)
    assert moved.status_code == 422
    assert client.put("/api/model-slots/strong", json={"provider": "openai", "model": "other"}, headers=h).status_code == 200


def test_a_first_save_without_a_key_is_refused(client):
    assert client.put("/api/model-slots/strong", json={"provider": "openai", "model": "m"}, headers=hdr(client, "approver@a.test")).status_code == 422


def test_roles_and_tenants(client):
    llm.TRANSPORT = fake()
    assert client.put("/api/model-slots/strong", json=GOOD, headers=hdr(client, "executive@a.test")).status_code == 403
    client.put("/api/model-slots/strong", json=GOOD, headers=hdr(client, "approver@a.test"))
    other = client.get("/api/model-slots", headers=hdr(client, "approver@b.test")).json()
    assert all(not s["key_set"] for s in other)
    assert client.post("/api/model-slots/strong/enable", headers=hdr(client, "approver@b.test")).status_code in (404, 409)
    assert client.put("/api/model-slots/bogus", json=GOOD, headers=hdr(client, "approver@a.test")).status_code == 404


def test_saving_and_enabling_are_audited_without_the_key(client):
    llm.TRANSPORT = fake()
    h = hdr(client, "approver@a.test")
    client.put("/api/model-slots/strong", json=GOOD, headers=h)
    client.post("/api/model-slots/strong/enable", headers=h)
    events = client.get("/api/audit", params={"object_type": "model_slot"}, headers=h).json()
    assert {"model_slot.save", "model_slot.enable"} <= {e["action"] for e in events}


# ---- results record slot and model version ----

def test_every_result_records_the_slot_and_the_model_version(client):
    llm.TRANSPORT = fake()
    h = hdr(client, "approver@a.test")
    client.put("/api/model-slots/small", json=GOOD, headers=h)
    with connect() as conn:
        tid = conn.execute("select id from tenant where name = 'Demo A'").fetchone()["id"]
        with pytest.raises(llm.SlotUnavailable):
            llm.complete(conn, tid, "small", [{"role": "user", "content": "hi"}], purpose="test")  # saved and checked, but not enabled
    client.post("/api/model-slots/small/enable", headers=h)
    llm.TRANSPORT = fake(reply_for=lambda kind, body: "hello")
    with connect() as conn:
        out = llm.complete(conn, tid, "small", [{"role": "user", "content": "hi"}], purpose="test")
        rows = conn.execute("select slot, provider, model, model_version, purpose, ok from slot_call where tenant_id = %s order by id", (tid,)).fetchall()
    assert out["text"] == "hello" and out["slot"] == "small" and out["model_version"] == "gpt-test-v2"
    assert rows[-1] == {"slot": "small", "provider": "openai", "model": "gpt-test", "model_version": "gpt-test-v2", "purpose": "test", "ok": True}
    assert rows[0]["purpose"] == "capability_check"  # the check itself is recorded too
