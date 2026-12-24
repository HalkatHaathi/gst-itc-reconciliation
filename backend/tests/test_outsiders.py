"""People outside the month's work: a CA with several clients, a supplier answering a chase, an auditor who only looks, and a lender's one-page summary."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.notice import parse
from tests.test_owner import P, bill, books, inv, load_2b, new_owner, statement
from tests.test_team_work import hire, listed, month


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_an_auditor_sees_only_the_months_given_and_changes_nothing(client):
    h, me = new_owner(client)
    books(client, h, bill(1, "A1", 100))
    books(client, h, bill(1, "A2", 100, day="05-12-2026"), period="2026-12")
    au, email, uid = hire(client, h, me, "auditor")
    assert client.put(f"/api/team/{uid}", json={"role": "auditor", "months": [P]}, headers=h).status_code == 200
    assert [m["period"] for m in client.get("/api/months", headers=au).json()] == [P]
    nov, dec = month(client, h)["id"], month(client, h, "2026-12")["id"]
    assert client.get(f"/api/months/{nov}/exceptions", headers=au).status_code == 200
    assert client.get(f"/api/months/{nov}/export.xlsx", headers=au).status_code == 200
    assert client.get(f"/api/months/{dec}/exceptions", headers=au).status_code == 404
    assert client.post(f"/api/months/{nov}/status", json={"status": "approved"}, headers=au).status_code == 403
    assert client.post("/api/work/settle", json={"items": [], "resolution": "carry"}, headers=au).status_code == 403
    assert client.get("/api/audit", headers=au).status_code == 200
    y = client.get("/api/years/2026-27/export.xlsx", headers=au)
    assert y.status_code == 200 and y.content[:2] == b"PK"
    assert client.get("/api/years/2026/export.xlsx", headers=au).status_code == 422


def test_a_ca_sees_every_client_and_applies_a_checked_rule_to_the_ones_ticked(client):
    h1, me1 = new_owner(client)
    ca, email, _ = hire(client, h1, me1, "ca")
    h2, _ = new_owner(client)
    h3, _ = new_owner(client)
    added = client.post("/api/team", json={"email": email, "role": "ca"}, headers=h2).json()
    assert added["one_time_password"] is None  # same login
    asked = client.get("/api/invites", headers=ca).json()[0]["id"]
    assert client.post(f"/api/invites/{asked}", json={"accept": True}, headers=ca).status_code == 422  # without the code the owner sends
    assert client.post(f"/api/invites/{asked}", json={"accept": True, "code": added["join_code"]}, headers=ca).status_code == 200
    clients = client.get("/api/companies", headers=ca).json()
    assert len(clients) == 2 and all("open" in c for c in clients)
    rule = next(r for r in client.get("/api/rules", headers=ca).json() if r["key"] == "notice_reply_days")
    r = client.post(f"/api/rules/{rule['id']}/resolve", json={"outcome": "revised", "new_value": {"DRC-01C": 7, "ASMT-10": 30}, "source_checked": "CGST rules 99 and 142"}, headers=ca)
    assert r.status_code == 200, r.text
    mine = next(c["id"] for c in clients if c["current"])
    other = next(c["id"] for c in clients if not c["current"])
    three = client.get("/api/companies", headers=h3).json()[0]["id"]  # a company where this CA is not
    done = client.post(f"/api/rules/{r.json()['id']}/copy", json={"companies": [other, three]}, headers=ca).json()
    assert [d["done"] for d in done] == [True, False]
    there = {"authorization": f"Bearer {client.post(f'/api/companies/{other}/open', headers=ca).json()['token']}"}
    copied = next(x for x in client.get("/api/rules", headers=there).json() if x["key"] == "notice_reply_days")
    assert copied["state"] == "Verified" and copied["value"] == {"DRC-01C": 7, "ASMT-10": 30}
    assert next(x for x in client.get("/api/rules", headers=h3).json() if x["key"] == "notice_reply_days")["state"] != "Verified"
    assert mine != other


def test_a_supplier_answers_through_the_link_and_the_team_sees_it_on_the_bill(client):
    h, _ = new_owner(client)
    books(client, h, bill(1, "A1", 100), bill(2, "B7", 300))
    load_2b(client, h, statement({1: [inv("A1", 100)]}))
    mid = month(client, h)["id"]
    assert client.post(f"/api/months/{mid}/chase/build", headers=h).status_code == 200
    item = next(i for i in client.get(f"/api/months/{mid}/chase", headers=h).json()["items"] if any(x["invoice_no"] == "B7" for x in i["invoices"]))
    msg = client.post(f"/api/chase/{item['id']}/draft", json={}, headers=h).json()
    assert client.post(f"/api/chase/messages/{msg['id']}/approve", json={"override_reason": "test"}, headers=h).status_code == 200
    token = client.get(f"/api/months/{mid}/chase/messages", headers=h).json()["messages"][-1]["reply_token"]
    form = client.get(f"/api/reply/{token}").json()
    assert [b["invoice_no"] for b in form["bills"]] == ["B7"] and set(form) == {"company", "supplier_name", "supplier_gstin", "period", "until", "bills", "last"}
    assert client.post(f"/api/reply/{token}", json={"answer": "filed"}).status_code == 422
    assert client.post(f"/api/reply/{token}", json={"answer": "filed", "filed_on": "2026-12-09", "as_filed": "B-7"}).status_code == 200
    assert client.get("/api/reply/not-a-real-link").status_code == 404
    row = next(i for i in listed(client, h)["items"] if i["invoice_no"] == "B7")
    assert row["supplier_says"]["answer"] == "filed" and row["supplier_says"]["as_filed"] == "B-7"
    client.post(f"/api/months/{mid}/chase/build", headers=h)  # building again keeps an item that went out, with its answer
    assert client.get(f"/api/reply/{token}").json()["last"]["answer"] == "filed"


def test_scrutiny_and_demand_notices_are_recorded_and_only_scrutiny_gets_a_draft(client):
    assert parse.parse("Form GST ASMT-10 dated 05/12/2026")["type"]["value"] == "ASMT-10"
    assert parse.parse("Form GST DRC-01 dated 05/12/2026")["type"]["value"] == "DRC-01"
    with pytest.raises(parse.UnsupportedNotice):
        parse.parse("Form GST DRC-01A dated 05/12/2026")
    h, _ = new_owner(client)
    books(client, h, bill(1, "A1", 100))
    load_2b(client, h, statement({1: [inv("A1", 50)]}))
    mid = month(client, h)["id"]
    for kind, drafts in (("ASMT-10", True), ("DRC-01", False)):
        n = client.post("/api/notices", json={"type": kind, "month_id": mid, "head": "total"}, headers=h).json()
        assert n["drafts"] is drafts
        assert client.post(f"/api/notices/{n['id']}/recompute", headers=h).status_code == 200
        r = client.post(f"/api/notices/{n['id']}/reply", headers=h)
        assert (r.status_code == 200) is drafts, r.text
        assert client.get(f"/api/notices/{n['id']}/evidence", headers=h).status_code == 200


def test_the_owner_gets_one_page_for_a_lender(client):
    h, me = new_owner(client)
    books(client, h, bill(1, "A1", 100), bill(2, "B1", 40))
    load_2b(client, h, statement({1: [inv("A1", 100)]}))
    r = client.get("/api/summary.pdf", headers=h)
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and b"Total" in r.content and b"Stuck" in r.content
    ex, _, _ = hire(client, h, me, "executive")
    assert client.get("/api/summary.pdf", headers=ex).status_code == 403


def test_someone_with_a_login_elsewhere_joins_a_company_only_after_saying_yes(client):
    h1, me1 = new_owner(client)
    ca, email, _ = hire(client, h1, me1, "ca")
    h2, _ = new_owner(client)
    r = client.post("/api/team", json={"email": email, "role": "approver"}, headers=h2).json()
    assert r["invited"] and r["one_time_password"] is None
    assert len(client.get("/api/companies", headers=ca).json()) == 1  # nothing opens yet
    asked = client.get("/api/invites", headers=ca).json()
    assert len(asked) == 1 and asked[0]["role"] == "approver"
    assert client.post(f"/api/companies/{asked[0]['id']}/open", headers=ca).status_code == 404
    assert [p for p in client.get("/api/team", headers=h2).json() if p["email"] == email][0]["invited"]
    assert client.post("/api/team", json={"email": email, "role": "ca"}, headers=h2).status_code == 409  # asked already
    assert client.post(f"/api/invites/{asked[0]['id']}", json={"accept": False}, headers=ca).status_code == 200
    assert client.get("/api/invites", headers=ca).json() == [] and not [p for p in client.get("/api/team", headers=h2).json() if p["email"] == email]
    code = client.post("/api/team", json={"email": email, "role": "ca"}, headers=h2).json()["join_code"]
    assert client.post(f"/api/invites/{asked[0]['id']}", json={"accept": True, "code": code}, headers=ca).status_code == 200
    assert len(client.get("/api/companies", headers=ca).json()) == 2
    assert client.post(f"/api/invites/{asked[0]['id']}", json={"accept": True}, headers=ca).status_code == 404
