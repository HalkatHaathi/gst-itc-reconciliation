from datetime import date
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.main import app
from app.notice import parse, reply
from app.rules import table

TEXT = ("Notice in Form GST DRC-01C dated 05/12/2026. It is noticed that for the month of November 2026 the input tax credit claimed in your return "
        "exceeds the credit available in your auto-drafted statement by an excess of Rs. 12,500.50. Please reply on or before 12/12/2026.")


# ---- parsing ----

def test_a_typed_notice_is_read_with_the_words_each_field_came_from():
    f = parse.parse(TEXT)
    assert f["type"]["value"] == "DRC-01C" and f["period"] == {"value": "2026-11", "quote": "month of November 2026"}
    assert f["stated_excess"]["value"] == "12500.50" and "12,500.50" in f["stated_excess"]["quote"]
    assert f["served_on"]["value"] == "2026-12-05" and f["deadline"]["value"] == "2026-12-12"
    assert all(v["quote"] in TEXT for v in f.values() if v)


def test_a_field_the_text_does_not_say_is_left_empty_and_other_types_stop():
    f = parse.parse("A reminder about your return. Please contact the office.")
    assert all(v is None for v in f.values())
    for t in ("Form DRC-07 summary of the order", "GST DRC-01A intimation"):
        with pytest.raises(parse.UnsupportedNotice):
            parse.parse(t)


# ---- the checks ----

N = {"type": "DRC-01C", "period": "2026-11", "head": "total", "stated_excess": D("100.00")}
M = [{"period": "2026-10", "claimed": "500.00", "supported": "400.00", "excess": "100.00", "unclaimed": "0.00"}]
T = {"claimed": "500.00", "supported": "400.00", "excess": "100.00", "unclaimed_on_portal": "0.00", "net_excess": "100.00"}
INV = [{"invoice_no": "INV/25/0012", "gstin": "29BBBBB1111B1Z5", "excess": "100.00", "belongs_to": "2026-10", "portal_month": "2026-10", "invoice_date": "2026-10-03", "what": "Not on the portal for any month held"}]
CITE = {"chunk_id": 1, "title": "Act", "quote": "Section 16(2) says x", "text": "Section 16(2) says x and Rule 36 says y"}
OK = {"unresolved": [], "stale": []}


def made(cites=()):
    return reply.draft(N, M, T, INV, "0.00", list(cites))


def facts():
    return reply.facts(N, M, T, INV, "0.00")


def test_a_draft_built_from_the_recompute_passes_every_check():
    assert reply.check(made(), facts(), [], OK) == []
    assert reply.check(made([CITE]), facts(), [CITE], OK) == []


def test_an_invented_number_a_missing_citation_and_an_outcome_prediction_are_each_caught():
    base = made()
    assert "number_not_in_the_recompute" in reply.check(base + "\nWe also paid 77500.00.", facts(), [], OK)
    assert "unresolved_citation:9" in reply.check(base, facts(), [], {"unresolved": [{"chunk_id": 9}], "stale": []})
    assert "stale_citation:1" in reply.check(base, facts(), [], {"unresolved": [], "stale": [{"chunk_id": 1}]})
    assert "marker_without_citation:[2]" in reply.check(base + " See [2].", facts(), [], OK)
    assert "uncited_reference:section16(4)" in reply.check(base + "\nUnder Section 16(4) the credit stands.", facts(), [], OK)
    assert "uncited_reference:rule37" in reply.check(base + "\nUnder Rule 37.", facts(), [CITE], OK)
    assert "uncited_reference:rule36" not in reply.check(base + "\nAs Rule 36 provides.", facts(), [CITE], OK)
    for bad in ("The demand will be dropped.", "We are confident of success.", "The notice is invalid.", "We have no liability."):
        assert any(p.startswith("predicts_an_outcome") for p in reply.check(base + "\n" + bad, facts(), [], OK)), bad
    assert reply.check("  ", facts(), [], OK) == ["empty"]


# ---- API ----

@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def clean(client):
    wipe()
    yield
    wipe()


def wipe():
    with connect() as conn:
        conn.execute("delete from notice")
        conn.execute("delete from chunk where doc_id in (select id from source_doc where url = 'https://test.invalid/act')")
        conn.execute("delete from source_doc where url = 'https://test.invalid/act'")
        conn.execute("delete from rule")
        table.seed(conn)


def hdr(client, email="executive@a.test"):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def notice(client, **kw):
    mid = next(m["id"] for m in client.get("/api/months", headers=hdr(client)).json() if m["period"] == "2026-11")
    nid = client.post("/api/notices", json={"type": "DRC-01C", "month_id": mid, "head": "total", **kw}, headers=hdr(client)).json()["id"]
    return nid


def recomputed(client, **kw):
    nid = notice(client, **kw)
    client.post(f"/api/notices/{nid}/recompute", headers=hdr(client))
    return nid


def test_the_text_fills_empty_fields_and_reports_disagreements(client):
    nid = notice(client, stated_excess="999.00")
    r = client.post(f"/api/notices/{nid}/text", json={"text": TEXT}, headers=hdr(client)).json()
    assert set(r["applied"]) == {"served_on", "deadline"} and [c["field"] for c in r["conflicts"]] == ["stated_excess"]
    assert r["conflicts"][0]["recorded"] == "999.00" and r["conflicts"][0]["in_the_text"] == "12500.50"
    got = client.get(f"/api/notices/{nid}", headers=hdr(client)).json()
    assert got["deadline"] == "2026-12-12" and got["deadline_source"] == "from the notice text" and got["stated_excess"] == "999.00"


def test_an_unsupported_notice_text_stops_with_a_message(client):
    nid = notice(client)
    r = client.post(f"/api/notices/{nid}/text", json={"text": "Form DRC-07 summary of the order."}, headers=hdr(client))
    assert r.status_code == 409 and "not supported" in r.json()["detail"]
    assert client.get(f"/api/notices/{nid}", headers=hdr(client)).json()["deadline"] is None


def test_a_draft_needs_the_recompute_first(client):
    assert client.post(f"/api/notices/{notice(client)}/reply", headers=hdr(client)).status_code == 409


def add_chunk():
    with connect() as conn:
        d = conn.execute("insert into source_doc (url, host, kind, title, content_hash, text, fetched_at, effective_from) values ('https://test.invalid/act', 'test.invalid', 'act', 'Test Act', 'h', 'Section 16(2) says x', now(), '2017-07-01') returning id").fetchone()["id"]
        return conn.execute("insert into chunk (doc_id, ord, text, section_ref) values (%s, 0, 'Section 16(2) says x', '16(2)') returning id", (d,)).fetchone()["id"]


def test_the_draft_uses_only_recomputed_numbers_and_cites_what_resolves(client, monkeypatch):
    from app.law import store
    cid = add_chunk()
    monkeypatch.setattr(store, "search", lambda *a, **k: [{"chunk_id": cid, "title": "Test Act", "text": "Section 16(2) says x"}])
    nid = recomputed(client, stated_excess="100.00")
    d = client.post(f"/api/notices/{nid}/reply", headers=hdr(client)).json()
    assert d["problems"] == [] and d["state"] == "draft" and "[1] Test Act" in d["body"] and d["citations"][0]["chunk_id"] == cid
    rec = client.get(f"/api/notices/{nid}", headers=hdr(client)).json()
    assert rec["total"]["claimed"] in d["body"] and all(i["invoice_no"] in d["body"] for i in rec["invoices"])
    assert "predict" in d["note"] and "Nothing is filed" in d["note"]


def test_a_draft_without_a_corpus_goes_without_references_and_says_so(client, monkeypatch):
    from app.law import store
    monkeypatch.setattr(store, "search", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no corpus")))
    d = client.post(f"/api/notices/{recomputed(client)}/reply", headers=hdr(client)).json()
    assert d["no_citations"] and "Legal references" not in d["body"] and d["problems"] == []


def test_only_a_ca_or_approver_can_mark_ready_and_only_when_the_checks_pass(client, monkeypatch):
    from app.law import store
    monkeypatch.setattr(store, "search", lambda *a, **k: [])
    nid = recomputed(client)
    ex, ap, ca = hdr(client), hdr(client, "approver@a.test"), hdr(client, "ca@a.test")
    d = client.post(f"/api/notices/{nid}/reply", headers=ex).json()
    url = f"/api/notices/{nid}/reply/{d['id']}"
    assert client.post(url + "/ready", headers=ex).status_code == 403
    e = client.put(url, json={"body": d["body"] + "\nThe demand will be dropped under Section 16(4)."}, headers=ex).json()
    assert {p.split(":")[0] for p in e["problems"]} == {"predicts_an_outcome", "uncited_reference"}
    bad = client.post(url + "/ready", headers=ap)
    assert bad.status_code == 409 and bad.json()["detail"]["problems"]
    fixed = client.put(url, json={"body": d["body"]}, headers=ex).json()
    assert fixed["problems"] == [] and fixed["state"] == "draft"
    r = client.post(url + "/ready", headers=ca).json()
    assert r["state"] == "ready" and r["marked_by"] == "ca@a.test"
    assert client.put(url, json={"body": d["body"] + " "}, headers=ex).json()["state"] == "draft"  # any edit withdraws readiness
    with connect() as conn:
        acts = {r["action"] for r in conn.execute("select action from audit_event where object_type = 'reply_draft'").fetchall()}
    assert {"notice.reply_draft", "notice.reply_edit", "notice.reply_ready"} <= acts


def test_replies_are_private_to_the_company(client, monkeypatch):
    from app.law import store
    monkeypatch.setattr(store, "search", lambda *a, **k: [])
    nid = recomputed(client)
    d = client.post(f"/api/notices/{nid}/reply", headers=hdr(client)).json()
    b = hdr(client, "approver@b.test")
    assert client.get(f"/api/notices/{nid}/reply", headers=b).status_code == 404
    assert client.post(f"/api/notices/{nid}/reply/{d['id']}/ready", headers=b).status_code == 404
    assert client.put(f"/api/notices/{nid}/reply/{d['id']}", json={"body": "x"}, headers=b).status_code == 404


def test_there_is_no_way_to_file_or_send_a_reply():
    paths = [p for p in app.openapi()["paths"] if "/notices" in p]
    assert paths and not any(w in p for p in paths for w in ("send", "file", "submit", "upload", "email"))
