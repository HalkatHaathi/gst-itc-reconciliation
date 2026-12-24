import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.gstin import make_gstin
from app.main import app
from app.match.run import run_matching
from app.rules import table
from app.suppliers import draft_eval, drafts

G1 = make_gstin("29", "BBBBB1111B")
ITEM = {"supplier_name": "Shree Traders", "ask_type": "file_gstr1", "invoices": [{"invoice_no": "INV/25/0012", "tax": "1800.00"}, {"invoice_no": "INV/25/0013", "tax": "910.50"}]}
P = "2026-11"


def test_the_template_names_every_invoice_amount_and_the_ask_and_passes_its_own_check():
    for lang in ("en", "hi"):
        for ask in drafts.ASKS:
            it = {**ITEM, "ask_type": ask}
            t = drafts.template(it, P, lang, "polite", "Accounts team")
            assert "INV/25/0012" in t and "910.50" in t and drafts.ASKS[ask][0] in t
            assert drafts.check(t, it, P, lang) == [], (lang, ask)


def test_a_cancelled_supplier_gets_no_message():
    with pytest.raises(drafts.NothingToSend):
        drafts.template({**ITEM, "ask_type": "ask_ca"}, P, "en", "polite", "A")


def test_each_kind_of_bad_draft_is_caught():
    t = drafts.template(ITEM, P, "en", "polite", "A")
    ok = lambda body, **kw: drafts.check(body, ITEM, P, kw.get("lang", "en"), kw.get("verified", False))
    assert "missing_invoice:INV/25/0013" in ok(t.replace("INV/25/0013", "the other one"))
    assert "number_not_in_the_facts" in ok(t + "\nPlease pay 47500.00 by 25")
    assert "wrong_ask:IRN" in ok(t.replace("GSTR-1", "IRN")) and "missing_ask:file_gstr1" in ok("Invoice INV/25/0012 INV/25/0013")
    assert any(p.startswith("accusation") for p in ok(t + "\nYou have defaulted."))
    assert any(p.startswith("accusation") for p in ok(t + "\nYour GSTIN was Cancelled."))
    assert "accusation:cancelled" not in ok(t + "\nYour registration is cancelled.", verified=True)  # a verified source allows saying so
    assert "accusation:cancelled" in ok(t + "\nYour registration is cancelled.")
    assert "not_hindi" in ok(t, lang="hi") and ok("", lang="en") == ["empty"]


def test_the_automatic_check_is_scored_on_good_and_deliberately_bad_drafts():
    r = draft_eval.run(n=100)
    assert r["good_drafts_rejected"] == 0 and r["good_drafts"] == 400
    assert set(r["bad_drafts"]) == set(draft_eval.KINDS)
    for k, v in r["bad_drafts"].items():
        assert v["made"] > 50 and v["caught"] == v["made"], k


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
        conn.execute("delete from chase_message")
        conn.execute("delete from chase_item")
        conn.execute("delete from supplier_filing")
        conn.execute("delete from supplier")
        conn.execute("delete from chase_setting")
        conn.execute("delete from book_record where invoice_no like 'PMTEST-%'")
        conn.execute("delete from rule")
        table.seed(conn)
        run_matching(conn, 1)


def hdr(client, email="executive@a.test"):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def month(client):
    return next(m["id"] for m in client.get("/api/months", headers=hdr(client)).json() if m["period"] == "2026-11")


def item(client, gstin=G1, status=None):
    with connect() as conn:
        n = conn.execute("select coalesce(max(row_no), 0) + 1 as n from book_record where tenant_id = 1 and period = '2026-11'").fetchone()["n"]
        for k in (1, 2):
            conn.execute("insert into book_record (tenant_id, period, row_no, supplier_name, supplier_gstin, invoice_no, invoice_date, taxable, igst, cgst, sgst, total, ledger)"
                         " values (1, '2026-11', %s, 'Message Test Supplier', %s, %s, '2026-11-05', 10000, 1800, 0, 0, 11800, 'Goods')", (n + k, gstin, f"PMTEST-{k}"))
        run_matching(conn, 1)
    if status:
        client.put("/api/suppliers", json={"gstin": gstin, "status": status}, headers=hdr(client))
    client.post(f"/api/months/{month(client)}/chase/build", headers=hdr(client))
    r = client.get(f"/api/months/{month(client)}/chase", headers=hdr(client)).json()
    return next(i for i in r["items"] if i["supplier_gstin"] == gstin)["id"]


def test_a_draft_names_the_invoices_passes_the_check_and_is_logged(client):
    iid = item(client)
    r = client.post(f"/api/chase/{iid}/draft", json={}, headers=hdr(client)).json()
    assert "PMTEST-1" in r["body"] and "PMTEST-2" in r["body"] and "1800.00" in r["body"] and r["problems"] == [] and r["source"] == "template"
    assert "does not send" in r["note"] and "No small model" in r["why"]
    log = client.get(f"/api/months/{month(client)}/chase/messages", headers=hdr(client)).json()["messages"][0]["log"]
    assert [e["event"] for e in log] == ["drafted"] and log[0]["actor"] == "executive@a.test"


def test_the_message_never_carries_the_risk_reasons_or_the_suppliers_gstin(client):
    iid = item(client)
    body = client.post(f"/api/chase/{iid}/draft", json={}, headers=hdr(client)).json()["body"]
    for leak in (G1, "risk", "late", "simulated", "feed"):
        assert leak.lower() not in body.lower()


def test_hindi_is_drafted_when_the_company_prefers_it(client):
    iid = item(client)
    assert client.put("/api/chase/setting", json={"language": "hi", "tone": "firm", "sender": "Meera, Accounts"}, headers=hdr(client, "approver@a.test")).status_code == 200
    r = client.post(f"/api/chase/{iid}/draft", json={}, headers=hdr(client)).json()
    assert "प्रिय" in r["body"] and "Meera, Accounts" in r["body"] and r["problems"] == []
    assert "Dear" in client.post(f"/api/chase/{iid}/draft", json={"language": "en"}, headers=hdr(client)).json()["body"]
    assert client.put("/api/chase/setting", json={"language": "fr"}, headers=hdr(client, "approver@a.test")).status_code == 422


def test_a_model_rewrite_is_used_only_when_it_passes_the_check(client, monkeypatch):
    iid = item(client)
    good = lambda conn, t, text, lang, tone: (text.replace("We hope you are well.", "Hope all is well."), "test-small-1")
    monkeypatch.setattr(drafts, "rewrite", good)
    r = client.post(f"/api/chase/{iid}/draft", json={}, headers=hdr(client)).json()
    assert r["source"] == "small model" and "Hope all is well." in r["body"]
    bad = lambda conn, t, text, lang, tone: (text + "\nYou defaulted last month and owe 99999.00", "test-small-1")
    monkeypatch.setattr(drafts, "rewrite", bad)
    r = client.post(f"/api/chase/{iid}/draft", json={}, headers=hdr(client)).json()
    assert r["source"] == "template" and "failed the check" in r["why"] and "defaulted" not in r["body"]


def test_the_model_is_given_only_the_facts_and_never_the_suppliers_gstin_or_risk(client, monkeypatch):
    seen = {}
    from app.slots import llm
    monkeypatch.setattr(llm, "complete", lambda conn, t, slot, messages, purpose, max_tokens=512: seen.update(prompt=messages[0]["content"], slot=slot) or {"text": "x", "model_version": "v"})
    iid = item(client)
    client.post(f"/api/chase/{iid}/draft", json={}, headers=hdr(client))
    assert seen["slot"] == "small" and "PMTEST-1" in seen["prompt"] and G1 not in seen["prompt"] and "risk" not in seen["prompt"].lower()


def test_edit_approve_and_copy_are_logged_with_who_and_a_failing_edit_cannot_be_approved(client):
    iid = item(client)
    mid = client.post(f"/api/chase/{iid}/draft", json={}, headers=hdr(client)).json()["id"]
    ex = hdr(client)
    r = client.put(f"/api/chase/messages/{mid}", json={"body": "Hello, pay up. You defaulted."}, headers=ex).json()
    assert r["state"] == "edited" and r["problems"]
    a = client.post(f"/api/chase/messages/{mid}/approve", json={}, headers=ex)
    assert a.status_code == 409 and a.json()["detail"]["problems"]
    assert client.post(f"/api/chase/messages/{mid}/approve", json={"override_reason": "x"}, headers=ex).status_code == 409  # only an Approver may override
    good = drafts.template({"supplier_name": "Message Test Supplier", "ask_type": "file_gstr1", "invoices": [{"invoice_no": "PMTEST-1", "tax": "1800.00"}, {"invoice_no": "PMTEST-2", "tax": "1800.00"}]}, P, "en", "polite", "Accounts team")
    assert client.put(f"/api/chase/messages/{mid}", json={"body": good}, headers=ex).json()["problems"] == []
    assert client.post(f"/api/chase/messages/{mid}/copied", headers=ex).status_code == 409  # not approved yet
    assert client.post(f"/api/chase/messages/{mid}/approve", json={}, headers=ex).json()["state"] == "approved"
    assert client.put(f"/api/chase/messages/{mid}", json={"body": good + "x"}, headers=ex).status_code == 409
    assert client.post(f"/api/chase/messages/{mid}/copied", headers=ex).json()["body"] == good
    m = client.get(f"/api/months/{month(client)}/chase/messages", headers=ex).json()["messages"][0]
    assert [e["event"] for e in m["log"]] == ["drafted", "edited", "edited", "approved", "copied_for_sending"] and m["state"] == "copied" and m["approved_by"] == "executive@a.test"
    assert {e["role"] for e in m["log"]} == {"executive"}


def test_an_approver_can_override_a_failing_check_with_a_logged_reason(client):
    iid = item(client)
    ap = hdr(client, "approver@a.test")
    mid = client.post(f"/api/chase/{iid}/draft", json={}, headers=ap).json()["id"]
    client.put(f"/api/chase/messages/{mid}", json={"body": drafts.template({"supplier_name": "Message Test Supplier", "ask_type": "file_gstr1", "invoices": [{"invoice_no": "PMTEST-1", "tax": "1800.00"}, {"invoice_no": "PMTEST-2", "tax": "1800.00"}]}, P, "en", "polite", "A") + "\nPlease reply by 20."}, headers=ap)
    r = client.post(f"/api/chase/messages/{mid}/approve", json={"override_reason": "A reply date is fine"}, headers=ap)
    assert r.status_code == 200 and r.json()["problems"]
    log = client.get(f"/api/months/{month(client)}/chase/messages", headers=ap).json()["messages"][0]["log"]
    assert "override: A reply date is fine" in log[-1]["note"]


def test_a_cancelled_supplier_gets_no_draft_and_the_ca_cannot_approve(client):
    iid = item(client, status="cancelled")
    r = client.post(f"/api/chase/{iid}/draft", json={}, headers=hdr(client))
    assert r.status_code == 409 and "CA" in r.json()["detail"]
    iid2 = item(client, gstin=make_gstin("29", "CCCCC2222C"))
    assert client.post(f"/api/chase/{iid2}/draft", json={}, headers=hdr(client, "ca@a.test")).status_code == 403


def test_another_company_cannot_see_or_touch_messages(client):
    iid = item(client)
    mid = client.post(f"/api/chase/{iid}/draft", json={}, headers=hdr(client)).json()["id"]
    b = hdr(client, "executive@b.test")
    assert client.post(f"/api/chase/{iid}/draft", json={}, headers=b).status_code == 404
    assert client.put(f"/api/chase/messages/{mid}", json={"body": "x"}, headers=b).status_code == 404
    assert client.post(f"/api/chase/messages/{mid}/approve", json={}, headers=b).status_code == 404
    assert client.get(f"/api/months/{month(client)}/chase/messages", headers=b).status_code == 404
