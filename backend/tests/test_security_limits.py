"""The 2026-12-23 audit's small fixes: auditor month limit, made-up data, and uploads that could exhaust or freeze the server."""
import io
import time
import tracemalloc
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi.testclient import TestClient

from app.db import connect
from app.intake.read import Unreadable, _col, open_zip, part, read
from app.law.embed import normalise
from app.main import app
from app.policy.api import _file_text
from app.slots import llm
from tests.test_owner import P, PW, bill, books, make_gstin, new_owner
from tests.test_team_work import hire, month


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_an_auditor_cannot_reach_another_month_by_spelling_it_differently(client):
    h, me = new_owner(client)
    books(client, h, bill(1, "A1", 100))
    books(client, h, bill(1, "A2", 100, day="05-12-2026"), period="2026-12")
    au, _, uid = hire(client, h, me, "auditor")
    assert client.put(f"/api/team/{uid}", json={"role": "auditor", "months": [P]}, headers=h).status_code == 200
    dec = month(client, h, "2026-12")["id"]
    text = str(dec)
    for spelled in (text, f"+{text}", f"%20{text}", f"{text[0]}_{text[1:]}" if len(text) > 1 else f"0{text}"):
        assert client.get(f"/api/months/{spelled}/exceptions", headers=au).status_code == 404, spelled
    assert client.get(f"/api/months/{dec}/exceptions", headers=au | {"host": "x/api/me?"}).status_code == 404
    assert client.post("/api/freshness/leads", json={}, headers=au | {"host": "x/api/me?"}).status_code == 403


def test_made_up_data_needs_a_demo_install_and_an_unsigned_month(client, monkeypatch):
    h, _ = new_owner(client)
    books(client, h, bill(1, "A1", 100))
    mid = month(client, h)["id"]
    assert client.post(f"/api/months/{mid}/status", json={"status": "approved", "confirm_open": True}, headers=h).status_code == 200
    for url in (f"/api/months/{mid}/payments/synthetic", f"/api/months/{mid}/rcm-imports/synthetic"):
        monkeypatch.setenv("SEED_DEMO", "1")
        assert client.post(url, headers=h).status_code in (403, 409), url  # signed off, or a role this owner does not have
        monkeypatch.delenv("SEED_DEMO")
        assert client.post(url, headers=h).status_code in (403, 404), url


def zipped(name: str, data: bytes, method=zipfile.ZIP_DEFLATED) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", method) as z:
        z.writestr(name, data)
    return out.getvalue()


def test_zip_parts_cannot_unpack_past_what_they_claim():
    with pytest.raises(Unreadable):
        open_zip(zipped("a", b"x", zipfile.ZIP_BZIP2))
    lying = bytearray(zipped("a", bytes(20_000_000)))
    for mark, at in ((b"PK\x03\x04", 22), (b"PK\x01\x02", 24)):  # the size in both headers
        i = lying.index(mark) + at
        lying[i:i + 4] = (10).to_bytes(4, "little")
    z = open_zip(bytes(lying))
    tracemalloc.start()
    with pytest.raises(zipfile.BadZipFile):
        part(z, "a")
    assert tracemalloc.get_traced_memory()[1] < 2_000_000
    tracemalloc.stop()


def test_oversized_tables_are_refused():
    assert _col("Z1") == 25
    for ref in ("ZZZZZZZ1", "ZZZ1", None):
        with pytest.raises(Unreadable):
            _col(ref)
    with pytest.raises(Unreadable):
        read("a.json", "[{" + ",".join(f'"k{i}":1' for i in range(501)) + "}]", None)
    with pytest.raises(Unreadable):
        read("a.csv", "a,b,c\n" + "1,2,3\n" * 20_001, None)


def test_crafted_text_does_not_stall_the_server():
    assert normalise("Section 16 (4) and 17(5)") == "section 16_4 16 and 17_5 17"
    start = time.perf_counter()
    normalise("1" * 200_000)
    _file_text("a.docx", zipped("word/document.xml", b"<" * 200_000))
    assert time.perf_counter() - start < 2


def test_the_shared_ai_key_cannot_be_overspent(client, monkeypatch):
    calls = []

    def provider(_):
        calls.append(1)
        time.sleep(0.2)
        return httpx.Response(500, text="down")

    for name, value in (("APP_AI_KEY", "test-shared-key"), ("APP_AI_MODEL", "m"), ("APP_AI_BASE_URL", "http://127.0.0.1:1"), ("ALLOW_PRIVATE_BASE_URL", "1"), ("APP_AI_DAILY_CALLS", "1")):
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(llm, "TRANSPORT", httpx.MockTransport(provider))
    h, _ = new_owner(client)
    tid = next(c["id"] for c in client.get("/api/companies", headers=h).json() if c["current"])

    def one(_):
        try:
            with connect() as conn:  # the failed call rolls this transaction back, as a failed request would
                llm.complete(conn, tid, "small", [{"role": "user", "content": "hi"}], "test")
        except (RuntimeError, llm.SlotUnavailable):
            pass

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(one, range(8)))
    one(None)
    assert len(calls) == 1  # one company, one call, however it is asked

    monkeypatch.setenv("APP_AI_DAILY_CALLS_TOTAL", "1")
    tid = client.post("/api/companies", json={"business": "Second Co", "gstin": make_gstin("29", f"{''.join(chr(65 + b % 26) for b in uuid.uuid4().bytes[:5])}0001Z")}, headers=h).json()["id"]
    one(None)
    assert len(calls) == 1  # another company does not get past the limit for everyone


def test_registering_an_email_first_does_not_get_you_into_the_company_that_invites_it(client):
    squatter_co, _ = new_owner(client)
    _, email, _ = hire(client, squatter_co, _, "executive")  # the squatter holds this login and its password
    victim_co, _ = new_owner(client)
    added = client.post("/api/team", json={"email": email, "role": "approver"}, headers=victim_co).json()
    assert added["invited"] and added["join_code"]
    squatter = {"authorization": f"Bearer {client.post('/api/login', json={'email': email, 'password': PW + 'executive'}).json()['token']}"}
    asked = client.get("/api/invites", headers=squatter).json()[0]["id"]
    for guess in ({"accept": True}, {"accept": True, "code": "guess"}):
        assert client.post(f"/api/invites/{asked}", json=guess, headers=squatter).status_code == 422
    assert len(client.get("/api/companies", headers=squatter).json()) == 1


def test_payments_and_settings_are_shown_to_whoever_signs(client):
    h, me = new_owner(client)
    books(client, h, bill(1, "A1", 100))
    other, _, _ = hire(client, h, me, "approver")
    third, _, _ = hire(client, h, {**me, "email": "c." + me["email"]}, "approver")  # someone who never touches the month
    mid = month(client, h)["id"]
    pay = {"payments": [{"invoice_no": "A1", "paid_on": "2026-11-20", "amount": "1100"}]}
    assert client.post("/api/payments", json=pay, headers=other).json()["added"] == 1
    approve = {"status": "approved", "confirm_open": True}
    assert client.post(f"/api/months/{mid}/status", json=approve, headers=other).status_code == 409  # loaded payments, so not their signature
    assert client.put("/api/owner/business", json={"sells_exempt": True}, headers=h).status_code == 200
    assert month(client, h)["settings_changed"]
    r = client.post(f"/api/months/{mid}/status", json={"status": "approved"}, headers=third)
    assert r.status_code == 409 and "changed setting" in r.json()["detail"]
    assert client.post(f"/api/months/{mid}/status", json=approve, headers=third).status_code == 200
