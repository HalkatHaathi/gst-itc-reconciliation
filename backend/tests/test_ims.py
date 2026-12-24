from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.ims import recommend
from app.main import app
from app.match.run import run_matching
from app.rules import table

CUTOFF, CREDIT = "ims_cutoff_day", "ims_credit_note_pending"
NOT_VERIFIED = table.Rule(CREDIT, "Needs CA", None, "not settled")
CANNOT_PEND = table.Rule(CREDIT, "Verified", {"may_stay_pending": False}, "")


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
        conn.execute("delete from ims_decision")
        conn.execute("delete from portal_record where invoice_no like 'TESTCN-%'")
        conn.execute("delete from rule")
        table.seed(conn)
        run_matching(conn, 1)


def hdr(client, email):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def verify(client, key, value):
    ca = hdr(client, "ca@a.test")
    rid = next(r["id"] for r in client.get("/api/rules", headers=ca).json() if r["key"] == key)
    r = client.post(f"/api/rules/{rid}/resolve", json={"outcome": "revised", "source_checked": "test source", "new_value": value}, headers=ca)
    assert r.status_code == 200, r.text


def month(client, h):
    return next(m["id"] for m in client.get("/api/months", headers=h).json() if m["period"] == "2026-11")


def ims(client, h):
    return client.get(f"/api/months/{month(client, h)}/ims", headers=h).json()


def add_credit_note(n="TESTCN-1"):
    with connect() as conn:
        conn.execute(
            "insert into portal_record (tenant_id, period, supplier_gstin, supplier_name, invoice_no, invoice_date, taxable, igst, cgst, sgst, supplier_filing_date, itc_available, doc_type)"
            " values (1, '2026-11', '27AAAAA0000A1Z5', 'Test Supplier', %s, '2026-11-03', 1000, 0, 90, 90, '2026-12-10', 'Y', 'credit_note')", (n,))
        run_matching(conn, 1)
    return n


# ---- the recommendation rules ----

def rec(**kw):
    base = dict(doc_type="invoice", status="reconciled", itc_available="Y", duplicate=False, has_proposal=False, deltas={}, cause=None, credit_rule=NOT_VERIFIED)
    return recommend.recommend(**{**base, **kw})


def test_an_exact_match_with_credit_available_is_a_verified_accept():
    r = rec()
    assert (r["recommendation"], r["state"]) == ("accept", "Verified") and r["reasons"]


@pytest.mark.parametrize("kw,why", [
    ({"status": "mismatched", "deltas": {"taxable": "400.00"}}, "differs"),
    ({"status": "only_on_portal"}, "books"),
    ({"status": "only_on_portal", "has_proposal": True}, "proposed"),
    ({"status": "mismatch_in_period"}, "another month"),
    ({"itc_available": "N"}, "not available"),
    ({"status": "reconciled", "duplicate": True}, "duplicate"),
])
def test_anything_short_of_an_exact_match_is_kept_pending_with_the_reason_and_is_not_verified(kw, why):
    r = rec(**kw)
    assert r["recommendation"] == "pending" and r["state"] == "Unverified lead" and why in " ".join(r["reasons"]).lower()


def test_the_explainers_proposed_cause_is_quoted_as_a_proposal():
    r = rec(status="mismatched", deltas={"taxable": "1.00"}, cause="INV_VALUE_DIFF")
    assert any("INV_VALUE_DIFF" in x and "proposal" in x.lower() for x in r["reasons"])


def test_credit_notes_are_flagged_and_an_unmatched_one_needs_a_person():
    ok = rec(doc_type="credit_note")
    assert ok["recommendation"] == "accept" and ok["credit_note"] is True
    lone = rec(doc_type="credit_note", status="only_on_portal")
    assert lone["recommendation"] is None and lone["credit_note"] is True and lone["cannot_pend"] is None and "Needs CA" in " ".join(lone["reasons"])
    firm = rec(doc_type="credit_note", status="only_on_portal", credit_rule=CANNOT_PEND)
    assert firm["cannot_pend"] is True and firm["recommendation"] is None
    assert rec(doc_type="invoice")["credit_note"] is False


# ---- the month screen ----

def test_every_portal_record_of_the_month_gets_a_recommendation_with_reasons(client):
    h = hdr(client, "executive@a.test")
    v = ims(client, h)
    with connect() as conn:
        n = conn.execute("select count(*) as n from portal_record where tenant_id = 1 and period = '2026-11'").fetchone()["n"]
    assert len(v["items"]) == n
    assert all(i["reasons"] and i["recommendation"] in ("accept", "pending", None) for i in v["items"])
    assert v["summary"]["accept_verified"] > 0 and "Nothing is sent to the portal" in v["note"]


def test_credit_notes_in_the_month_are_flagged_and_firm_once_the_rule_is_verified(client):
    h = hdr(client, "executive@a.test")
    cn = add_credit_note()
    item = next(i for i in ims(client, h)["items"] if i["invoice_no"] == cn)
    assert item["credit_note"] is True and item["cannot_pend"] is None and item["recommendation"] is None
    verify(client, CREDIT, {"may_stay_pending": False})
    item = next(i for i in ims(client, h)["items"] if i["invoice_no"] == cn)
    assert item["cannot_pend"] is True


# ---- decisions ----

def first_verified_accept(client, h):
    return next(i for i in ims(client, h)["items"] if i["recommendation"] == "accept" and i["state"] == "Verified")


def test_only_an_approver_can_decide_and_the_decision_is_audited_with_role(client):
    item = first_verified_accept(client, hdr(client, "executive@a.test"))
    ex, ap = hdr(client, "executive@a.test"), hdr(client, "approver@a.test")
    assert client.post(f"/api/ims/{item['portal_id']}/decision", json={"decision": "accept"}, headers=ex).status_code == 403
    assert client.post(f"/api/ims/{item['portal_id']}/decision", json={"decision": "accept"}, headers=hdr(client, "ca@a.test")).status_code == 403
    assert client.post(f"/api/ims/{item['portal_id']}/decision", json={"decision": "accept"}, headers=ap).status_code == 200
    ev = [e for e in client.get("/api/audit", params={"object_type": "ims_decision"}, headers=ap).json() if e["action"] == "ims.decide"]
    assert ev and ev[0]["role"] == "approver" and ev[0]["after"]["decision"] == "accept" and ev[0]["after"]["role"] == "approver"
    shown = next(i for i in ims(client, ex)["items"] if i["portal_id"] == item["portal_id"])
    assert shown["decision"]["decision"] == "accept" and shown["decision"]["by"] == "approver@a.test" and shown["decision"]["role"] == "approver"


def test_going_against_the_recommendation_needs_a_written_reason(client):
    ap = hdr(client, "approver@a.test")
    item = first_verified_accept(client, ap)
    url = f"/api/ims/{item['portal_id']}/decision"
    assert client.post(url, json={"decision": "reject"}, headers=ap).status_code == 422
    assert client.post(url, json={"decision": "reject", "note": "  "}, headers=ap).status_code == 422
    assert client.post(url, json={"decision": "reject", "note": "Supplier confirmed it was issued in error"}, headers=ap).status_code == 200


def test_a_credit_note_cannot_be_kept_pending_once_that_rule_is_verified(client):
    ap = hdr(client, "approver@a.test")
    cn = add_credit_note()
    pid = next(i["portal_id"] for i in ims(client, ap)["items"] if i["invoice_no"] == cn)
    assert client.post(f"/api/ims/{pid}/decision", json={"decision": "pending", "note": "wait for the supplier"}, headers=ap).status_code == 200  # not yet verified
    verify(client, CREDIT, {"may_stay_pending": False})
    r = client.post(f"/api/ims/{pid}/decision", json={"decision": "pending", "note": "wait for the supplier"}, headers=ap)
    assert r.status_code == 409 and "pending" in r.json()["detail"].lower()
    assert client.post(f"/api/ims/{pid}/decision", json={"decision": "accept", "note": "Matches the supplier's letter"}, headers=ap).status_code == 200


def test_bulk_accept_takes_only_verified_accept_items_and_is_all_or_nothing(client):
    ap = hdr(client, "approver@a.test")
    items = ims(client, ap)["items"]
    good = [i["portal_id"] for i in items if i["recommendation"] == "accept" and i["state"] == "Verified"][:5]
    bad = next(i["portal_id"] for i in items if i["state"] != "Verified" or i["recommendation"] != "accept")
    mid = month(client, ap)
    url = f"/api/months/{mid}/ims/bulk-accept"
    r = client.post(url, json={"portal_ids": good + [bad]}, headers=ap)
    assert r.status_code == 409 and bad in r.json()["detail"]["refused"]
    assert all(i["decision"] is None for i in ims(client, ap)["items"])  # nothing was recorded
    assert client.post(url, json={"portal_ids": good}, headers=hdr(client, "executive@a.test")).status_code == 403
    assert client.post(url, json={"portal_ids": good}, headers=ap).json() == {"accepted": 5}
    done = {i["portal_id"] for i in ims(client, ap)["items"] if i["decision"]}
    assert done == set(good)
    events = [e for e in client.get("/api/audit", params={"object_type": "ims_decision"}, headers=ap).json() if e["action"] == "ims.bulk_accept"]
    # the audit log is append-only and keeps earlier runs, so look for this run's five among them
    assert {e["object_id"] for e in events} >= {str(g) for g in good} and all(e["role"] == "approver" for e in events)


# ---- the preview of what happens on the cut-off day ----

def test_the_preview_counts_untouched_records_and_names_the_date_only_when_the_cutoff_is_verified(client):
    ap = hdr(client, "approver@a.test")
    v = ims(client, ap)
    assert v["cutoff"]["rule"]["state"] == "Needs CA" and v["cutoff"]["date"] is None
    total = len(v["items"])
    assert v["deemed"]["count"] == total and v["deemed"]["against_recommendation"] > 0
    ids = [i["portal_id"] for i in v["items"] if i["recommendation"] == "accept" and i["state"] == "Verified"][:3]
    client.post(f"/api/months/{month(client, ap)}/ims/bulk-accept", json={"portal_ids": ids}, headers=ap)
    assert ims(client, ap)["deemed"]["count"] == total - 3
    verify(client, CUTOFF, {"day": 14})
    c = ims(client, ap)["cutoff"]
    assert c["rule"]["state"] == "Verified" and c["date"] == date(2026, 12, 14).isoformat()


def test_a_credit_note_kept_pending_still_counts_as_deemed_accepted_when_it_cannot_be_pended(client):
    ap = hdr(client, "approver@a.test")
    cn = add_credit_note()
    pid = next(i["portal_id"] for i in ims(client, ap)["items"] if i["invoice_no"] == cn)
    client.post(f"/api/ims/{pid}/decision", json={"decision": "pending", "note": "wait for the supplier"}, headers=ap)
    before = ims(client, ap)["deemed"]["count"]  # kept pending and allowed to be, so it counts as touched
    verify(client, CREDIT, {"may_stay_pending": False})
    assert ims(client, ap)["deemed"]["count"] == before + 1  # now "kept pending" changes nothing: it is deemed accepted anyway
    client.post(f"/api/ims/{pid}/decision", json={"decision": "reject", "note": "Not our supplier"}, headers=ap)
    assert ims(client, ap)["deemed"]["count"] == before


# ---- isolation and the portal boundary ----

def test_another_tenant_cannot_see_or_decide_these_records(client):
    a, b = hdr(client, "approver@a.test"), hdr(client, "approver@b.test")
    item = first_verified_accept(client, a)
    assert client.get(f"/api/months/{month(client, a)}/ims", headers=b).status_code == 404
    assert client.post(f"/api/ims/{item['portal_id']}/decision", json={"decision": "accept"}, headers=b).status_code == 404
    assert client.post(f"/api/months/{month(client, a)}/ims/bulk-accept", json={"portal_ids": [item["portal_id"]]}, headers=b).status_code == 404


def test_nothing_in_the_ims_code_can_reach_the_portal_or_any_network():
    src = "\n".join(p.read_text() for p in Path(recommend.__file__).parent.glob("*.py"))
    for word in ("httpx", "requests", "urllib", "socket", "aiohttp", "slots", "system1", "gst.gov.in"):
        assert word not in src, word
