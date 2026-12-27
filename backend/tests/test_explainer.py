import json

import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.explain import actions, evidence
from app.explain.router import route, settle
from app.explain.run import explain_month
from app.main import app
from app.match.exceptions import ExceptionRecord
from app.taxonomy import CLASSES


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def clean():
    yield
    with connect() as conn:
        conn.execute("delete from explanation")
        conn.execute("update router_threshold set high = 0.900, low = 0.600, provisional = true, model_version = null")


def hdr(client, email):
    token = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {token}"}


def run_explain(client, email="executive@a.test"):
    h = hdr(client, email)
    mid = client.get("/api/months", headers=h).json()[0]["id"]
    r = client.post(f"/api/months/{mid}/explain", headers=h)
    assert r.status_code == 200, r.text
    return mid, h, r.json()


def items(client, mid, h, **params):
    return client.get(f"/api/months/{mid}/explanations", params=params, headers=h).json()


# ---- routing ----

def test_router_uses_the_configured_thresholds_and_abstains_on_unknown():
    assert route("INV_VALUE_DIFF", 0.95, "mismatched", 0.9, 0.6)[0] == "proposal"
    assert route("INV_VALUE_DIFF", 0.75, "mismatched", 0.9, 0.6)[0] == "second_opinion"
    assert route("INV_VALUE_DIFF", 0.40, "mismatched", 0.9, 0.6)[0] == "human"
    assert route("UNKNOWN", 0.99, "mismatched", 0.9, 0.6)[0] == "human"
    assert route("INV_VALUE_DIFF", 0.75, "mismatched", 0.7, 0.6)[0] == "proposal"  # same p, other config


def test_a_cause_that_needs_a_portal_record_cannot_be_a_proposal_when_there_is_none():
    q, why = route("INV_VALUE_DIFF", 0.99, "only_in_books", 0.9, 0.6)
    assert q == "human" and "conflict" in why.lower()
    q, why = route("SUP_LATE_FILING", 0.99, "mismatched", 0.9, 0.6)
    assert q == "human" and "conflict" in why.lower()


def test_a_cause_the_records_cannot_support_is_not_named():
    for cause in ("ELG_RCM", "ELG_IMPORT", "ELG_ECOM_NO_GSTIN", "BUY_BULK_JOURNAL", "SUP_LATE_FILING", "BUY_PARTIAL_INVNO", "INV_WRONG_GSTIN"):
        assert settle(cause, 0.99, "only_in_books", False, "absent", False)[0] == "UNKNOWN", cause
    assert settle("BUY_PARTIAL_INVNO", 0.95, "only_in_books", False, "in_2b", True) == ("BUY_PARTIAL_INVNO", 0.95)  # a look-alike was found
    assert settle("BUY_PARTIAL_INVNO", 0.95, "only_in_books", False, "not_filed", False) == ("SUP_LATE_FILING", 1.0)  # a source says so
    assert settle("BUY_LATE_BOOKING", 0.4, "mismatch_in_period", False, "in_2b", False) == ("TIM_PERIOD_MISMATCH", 1.0)
    assert settle("INV_VALUE_DIFF", 0.9, "mismatch_in_period", False, "in_2b", False) == ("INV_VALUE_DIFF", 0.9)
    assert settle("ELG_RCM", 0.9, "only_in_books", True, "absent", False) == ("INV_DUPLICATE", 1.0)


def test_the_two_numbers_are_compared_before_anyone_is_told_of_a_typing_mistake():
    from app.match.exceptions import number_match
    assert number_match("value_date", "KTQ00152", ["GST/2026/152"]) == "same_serial"
    assert number_match("value_date", "INV-154", ["INV-145"]) == "one_char"
    assert number_match("value_date", "INV-145", ["GST/2026/99", "INV-146"]) == "one_char"  # the closest look-alike counts
    assert number_match("value_date", "INV-145", ["GST/2026/99"]) == number_match("value_date", "ABC", ["XYZ"]) == "different"
    assert number_match("normalised_number", "INV-60", ["INV/60"]) == "same"
    assert rec(proposal_tier="value_date", number_match="same_serial").lookalike and not rec(proposal_tier="value_date", number_match="different").lookalike


# ---- evidence ----

def rec(**kw):
    from decimal import Decimal
    base = dict(book_id=7, status="mismatched", duplicate=False, gstin_valid=True, invno_valid=True, invno="INV-145",
                taxable=Decimal("1000.00"), deltas={"taxable": "5.00"}, date_delta_days=0, proposal_tier=None, proposal_candidates=0)
    return ExceptionRecord(**{**base, **kw})


def test_supplied_evidence_names_only_what_the_record_has():
    ev = evidence.supplied(rec(), {"id": 9, "invoice_no": "INV-145", "taxable": "1005.00"}, [])
    assert {"book:7", "portal:9", "f:status", "f:delta.taxable", "f:gstin_valid", "f:invno_valid"} <= set(ev)
    assert "f:proposal_tier" not in ev and "f:duplicate" not in ev


def test_citations_are_drawn_from_the_supplied_evidence_and_never_empty():
    ev = evidence.supplied(rec(), {"id": 9, "invoice_no": "INV-145", "taxable": "1005.00"}, [])
    for cause in [*CLASSES, "UNKNOWN"]:
        cites = evidence.select_citations(cause, ev, 7)
        assert cites and evidence.outside(cites, ev) == []
    assert "portal:9" in evidence.select_citations("INV_VALUE_DIFF", ev, 7)


def test_an_id_outside_the_supplied_evidence_is_detected():
    ev = evidence.supplied(rec(), None, [])
    assert evidence.outside(["f:status", "f:made_up", "book:99"], ev) == ["f:made_up", "book:99"]


def test_every_cause_has_a_next_action_and_unknown_asks_for_a_person():
    assert set(actions.ACTIONS) == {*CLASSES, "UNKNOWN"}
    assert all(a.strip() for a in actions.ACTIONS.values())


# ---- the run ----

def test_every_exception_gets_an_explanation_with_cause_probability_route_evidence_and_action(client):
    mid, h, summary = run_explain(client)
    got = items(client, mid, h)
    assert len(got) == 97 == sum(summary["by_queue"].values())
    for i in got:
        assert i["cause"] in {*CLASSES, "UNKNOWN"} and 0 <= i["p"] <= 1
        assert i["route"] == "local" and i["queue"] in ("proposal", "second_opinion", "human")
        assert i["evidence"] and set(i["evidence"]) <= set(i["supplied"]), "evidence must be ids from the supplied items"
        assert i["action"] and i["state"] == "pending" and i["queue_reason"]
    causes = {i["cause"] for i in got}  # no filing-date source here, so nobody is accused of filing late
    assert causes == {"UNKNOWN", "INV_NUMBER_FORMAT", "INV_VALUE_DIFF"}
    assert all("Choose" not in i["label"] for i in got)  # that sentence is for the model


def test_the_route_says_local_and_the_model_is_named(client):
    mid, h, _ = run_explain(client)
    got = items(client, mid, h)
    assert {i["route"] for i in got} == {"local"} and all("local" in i["model"] for i in got)


def test_thresholds_are_config_rows_that_change_routing_and_are_marked_provisional(client):
    mid, h, _ = run_explain(client)
    base = items(client, mid, h)
    assert all(i["provisional"] for i in base) and {i["high"] for i in base} == {0.9}
    ap = hdr(client, "approver@a.test")
    assert client.put("/api/router-thresholds/cause", json={"high": 1.0, "low": 0.999999}, headers=ap).status_code == 200
    client.post(f"/api/months/{mid}/explain", headers=hdr(client, "executive@a.test"))
    assert {i["queue"] for i in items(client, mid, h)} == {"human"}


def test_threshold_changes_are_role_checked_validated_and_audited(client):
    ex, ap = hdr(client, "executive@a.test"), hdr(client, "approver@a.test")
    assert client.put("/api/router-thresholds/cause", json={"high": 0.8, "low": 0.5}, headers=ex).status_code == 403
    assert client.put("/api/router-thresholds/cause", json={"high": 0.5, "low": 0.8}, headers=ap).status_code == 422
    assert client.put("/api/router-thresholds/cause", json={"high": 1.5, "low": 0.5}, headers=ap).status_code == 422
    assert client.put("/api/router-thresholds/nope", json={"high": 0.8, "low": 0.5}, headers=ap).status_code == 404
    r = client.put("/api/router-thresholds/cause", json={"high": 0.8, "low": 0.5}, headers=ap).json()
    assert r["high"] == 0.8 and r["provisional"] is True
    ev = client.get("/api/audit", params={"object_type": "router_threshold"}, headers=ap).json()[0]
    assert ev["action"] == "router.thresholds" and ev["before"]["high"] == 0.9 and ev["after"]["high"] == 0.8


def test_an_explanation_citing_anything_outside_the_supplied_evidence_is_rejected_and_queued_for_a_human(client):
    client.get("/health")
    with connect() as conn:
        tid = conn.execute("select id from tenant where name = 'Demo A'").fetchone()["id"]
        explain_month(conn, tid, "2026-11", select=lambda cause, ev, book_id: ["f:status", "f:invented"])
        rows = conn.execute("select queue, queue_reason, evidence, cause from explanation where tenant_id = %s", (tid,)).fetchall()
    assert len(rows) == 97 and {r["queue"] for r in rows} == {"human"}
    assert all("f:invented" in r["queue_reason"] and "outside" in r["queue_reason"].lower() for r in rows)
    assert all("f:invented" not in r["evidence"] for r in rows), "the invented id is not kept as evidence"


def test_an_empty_citation_list_is_also_rejected(client):
    client.get("/health")
    with connect() as conn:
        tid = conn.execute("select id from tenant where name = 'Demo A'").fetchone()["id"]
        explain_month(conn, tid, "2026-11", select=lambda cause, ev, book_id: [])
        assert {r["queue"] for r in conn.execute("select queue from explanation where tenant_id = %s", (tid,)).fetchall()} == {"human"}


# ---- human decisions ----

def test_accept_edit_reject_are_recorded_with_the_reviewer_and_audit_logged(client):
    mid, h, _ = run_explain(client)
    ap = hdr(client, "approver@a.test")
    a, b, c = items(client, mid, h)[:3]
    assert client.post(f"/api/explanations/{a['id']}/decision", json={"decision": "accept"}, headers=h).status_code == 200
    r = client.post(f"/api/explanations/{b['id']}/decision", json={"decision": "edit", "cause": "BUY_MANUAL_ENTRY", "action": "Fix the books entry", "note": "typo in our entry"}, headers=h)
    assert r.status_code == 200 and r.json()["state"] == "edited"
    assert client.post(f"/api/explanations/{c['id']}/decision", json={"decision": "reject", "note": "wrong"}, headers=h).status_code == 200
    after = {i["id"]: i for i in items(client, mid, h)}
    assert after[a["id"]]["state"] == "accepted" and after[a["id"]]["final_cause"] == a["cause"]
    assert after[b["id"]]["final_cause"] == "BUY_MANUAL_ENTRY" and after[b["id"]]["final_action"] == "Fix the books entry" and after[b["id"]]["cause"] == b["cause"]
    assert after[c["id"]]["state"] == "rejected" and after[c["id"]]["reviewed_by"] == "executive@a.test"
    for i, act in ((a, "accept"), (b, "edit"), (c, "reject")):
        ev = client.get("/api/audit", params={"object_type": "explanation", "object_id": i["id"]}, headers=ap).json()[0]
        assert ev["action"] == f"explanation.{act}" and ev["actor_email"] == "executive@a.test" and ev["before"]["cause"] == i["cause"]


def test_decisions_are_validated_final_role_checked_and_tenant_scoped(client):
    mid, h, _ = run_explain(client)
    first = items(client, mid, h)[0]["id"]
    url = f"/api/explanations/{first}/decision"
    assert client.post(url, json={"decision": "accept"}, headers=hdr(client, "ca@a.test")).status_code == 403
    assert client.post(url, json={"decision": "accept"}, headers=hdr(client, "executive@b.test")).status_code == 404
    assert client.post(url, json={"decision": "edit", "cause": "NOT_A_CAUSE"}, headers=h).status_code == 422
    assert client.post(url, json={"decision": "edit"}, headers=h).status_code == 422
    assert client.post(url, json={"decision": "maybe"}, headers=h).status_code == 422
    assert client.post(url, json={"decision": "accept"}, headers=h).status_code == 200
    assert client.post(url, json={"decision": "reject"}, headers=h).status_code == 409


def test_rerunning_keeps_decided_explanations_and_does_not_duplicate(client):
    mid, h, _ = run_explain(client)
    first = items(client, mid, h)[0]
    client.post(f"/api/explanations/{first['id']}/decision", json={"decision": "accept"}, headers=h)
    client.post(f"/api/months/{mid}/explain", headers=h)
    got = items(client, mid, h)
    assert len(got) == 97 and next(i for i in got if i["id"] == first["id"])["state"] == "accepted"


def test_explanations_are_not_visible_to_another_tenant(client):
    mid, h, _ = run_explain(client)
    b = hdr(client, "executive@b.test")
    assert client.get(f"/api/months/{mid}/explanations", headers=b).status_code == 404
    assert client.post(f"/api/months/{mid}/explain", headers=b).status_code == 404
