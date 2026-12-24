from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.law import store
from app.main import app
from app.match.run import run_matching
from app.policy import check, schema
from app.rules import table

TODAY = date(2026, 11, 30)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
    for t in (1, 2):  # a tolerance set here changed the matching, so put it back for the next file
        with connect() as conn:
            run_matching(conn, t)


@pytest.fixture(autouse=True)
def clean(client):
    wipe()
    yield
    wipe()


def wipe():
    with connect() as conn:
        for t in (1, 2):
            store.remove_policy(conn, t)
        conn.execute("delete from policy_version")
        conn.execute("delete from rule")
        table.seed(conn)


def hdr(client, email):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def verify(client, key, value):
    ca = hdr(client, "ca@a.test")
    rid = next(r["id"] for r in client.get("/api/rules", headers=ca).json() if r["key"] == key)
    r = client.post(f"/api/rules/{rid}/resolve", json={"outcome": "revised", "source_checked": "test source", "new_value": value}, headers=ca)
    assert r.status_code == 200, r.text


def put(client, who, answers, reason="test"):
    return client.put("/api/policy", json={"answers": answers, "reason": reason}, headers=hdr(client, who))


def view(client, who="approver@a.test"):
    return client.get("/api/policy", headers=hdr(client, who)).json()


# ---- the questionnaire ----

def test_the_questionnaire_covers_the_five_areas_in_the_ticket():
    keys = {q["key"] for q in schema.QUESTIONS}
    assert {"ims_handling", "value_tolerance_rupees", "approval_limit_rupees", "ledger_category_map", "vendor_handling"} <= keys


def test_answers_are_validated():
    assert schema.validate({"value_tolerance_rupees": -1}) and schema.validate({"ims_handling": "whatever"})
    assert schema.validate({"unknown_key": 1}) and schema.validate({"ledger_category_map": {"Repairs": ""}})
    assert schema.validate({"value_tolerance_rupees": True})
    assert schema.validate({"value_tolerance_rupees": 5, "ims_handling": "review_all", "ledger_category_map": {"Repairs": "repairs"}}) == []


def test_the_approver_saves_answers_and_everyone_in_the_tenant_can_read_them(client):
    r = put(client, "approver@a.test", {"value_tolerance_rupees": 5, "ims_handling": "review_all"})
    assert r.status_code == 200 and r.json()["version"] == 1
    for who in ("executive@a.test", "ca@a.test"):
        v = view(client, who)
        assert v["entries"]["value_tolerance_rupees"] == 5 and v["version"] == 1
    assert view(client)["questions"]


def test_only_the_approver_changes_policy(client):
    for who in ("executive@a.test", "ca@a.test"):
        assert put(client, who, {"value_tolerance_rupees": 5}).status_code == 403
    assert put(client, "approver@a.test", {"value_tolerance_rupees": -5}).status_code == 422
    assert put(client, "approver@a.test", {"nonsense": 1}).status_code == 422


def test_every_change_is_a_new_version_and_nothing_is_overwritten(client):
    put(client, "approver@a.test", {"value_tolerance_rupees": 5}, "first")
    put(client, "approver@a.test", {"value_tolerance_rupees": 10}, "raise it")
    again = put(client, "approver@a.test", {"value_tolerance_rupees": 10}, "no change")
    assert again.json()["version"] == 2 and again.json()["unchanged"] is True
    h = client.get("/api/policy/versions", headers=hdr(client, "executive@a.test")).json()
    assert [v["version"] for v in h] == [2, 1] and h[0]["reason"] == "raise it" and h[0]["changed"] == ["value_tolerance_rupees"]
    assert h[0]["by"] == "approver@a.test" and h[1]["entries"]["value_tolerance_rupees"] == 5


def test_a_change_must_say_why(client):
    assert put(client, "approver@a.test", {"value_tolerance_rupees": 5}, reason="  ").status_code == 422


def test_changes_are_audit_logged_with_before_and_after(client):
    put(client, "approver@a.test", {"value_tolerance_rupees": 5})
    put(client, "approver@a.test", {"value_tolerance_rupees": 9})
    ev = [e for e in client.get("/api/audit", params={"object_type": "policy"}, headers=hdr(client, "approver@a.test")).json() if e["action"] == "policy.change"]
    assert ev[0]["role"] == "approver" and ev[0]["after"]["entries"]["value_tolerance_rupees"] == 9 and ev[0]["before"]["entries"]["value_tolerance_rupees"] == 5


# ---- conflicts with law ----

PLANTED = [
    ("ims_credit_notes_may_stay_pending", True, "ims_credit_note_pending", {"may_stay_pending": False}),
    ("ims_cutoff_day", 20, "ims_cutoff_day", {"day": 14}),
    ("claim_deadline", {"month": 12, "day": 31}, "section_16_4_deadline", {"month": 11, "day": 30}),
    ("claim_threshold_rupees", 90000, "claim_comparison_threshold", {"rupees": 45000}),
    ("always_claim_categories", ["Staff welfare", "Repairs"], "blocked_credit_list_17_5", {"categories": ["Staff welfare", "Club dues"]}),
]


@pytest.mark.parametrize("key,value,rule,law", PLANTED)
def test_each_planted_conflict_with_a_verified_rule_is_caught(client, key, value, rule, law):
    put(client, "approver@a.test", {key: value})
    verify(client, rule, law)
    found = [c for c in view(client)["checks"] if c["key"] == key]
    assert len(found) == 1 and found[0]["state"] == "Conflicting" and found[0]["rule_key"] == rule and found[0]["reason"]


@pytest.mark.parametrize("key,value,rule,law", PLANTED)
def test_a_policy_that_agrees_or_is_stricter_is_not_flagged(client, key, value, rule, law):
    ok = {"ims_credit_notes_may_stay_pending": False, "ims_cutoff_day": 14, "claim_deadline": {"month": 10, "day": 31}, "claim_threshold_rupees": 30000, "always_claim_categories": ["Repairs"]}[key]
    put(client, "approver@a.test", {key: ok})
    verify(client, rule, law)
    assert [c for c in view(client)["checks"] if c["key"] == key] == []


@pytest.mark.parametrize("key,value,rule,law", PLANTED)
def test_against_a_rule_nobody_has_verified_the_check_says_it_could_not_check(client, key, value, rule, law):
    if rule in table.STANDARD:
        pytest.skip("a standard rule is used without a CA, so there is something to check against")
    put(client, "approver@a.test", {key: value})
    found = [c for c in view(client)["checks"] if c["key"] == key]
    assert len(found) == 1 and found[0]["state"] == "Could not check" and "Needs CA" in found[0]["reason"]


def test_a_conflict_is_displayed_but_does_not_block_saving(client):
    verify(client, "ims_cutoff_day", {"day": 14})
    assert put(client, "approver@a.test", {"ims_cutoff_day": 20}).status_code == 200


# ---- precedence: law, then policy, then default ----

def test_law_beats_policy_beats_default(client):
    put(client, "approver@a.test", {"ims_cutoff_day": 20, "value_tolerance_rupees": 7})
    with connect() as conn:
        user_tenant = 1
        assert check.effective(conn, user_tenant, "value_tolerance_rupees", 1, TODAY) == {"value": 7, "source": "policy"}
        assert check.effective(conn, user_tenant, "approval_limit_rupees", 100, TODAY) == {"value": 100, "source": "default"}
        assert check.effective(conn, user_tenant, "ims_cutoff_day", 15, TODAY)["source"] == "policy"  # law not verified: policy stands, flagged elsewhere
    verify(client, "ims_cutoff_day", {"day": 14})
    with connect() as conn:
        assert check.effective(conn, 1, "ims_cutoff_day", 15, TODAY) == {"value": 14, "source": "law"}


# ---- documents and tenant isolation ----

def test_a_policy_document_is_indexed_as_company_policy_and_searchable(client):
    ap = hdr(client, "approver@a.test")
    r = client.post("/api/policy/documents", json={"title": "Vendor handling note", "text": "Section 1. We hold payment to any vendor with two missed filings in a row.\n\nSection 2. Repairs go to the repairs ledger."}, headers=ap)
    assert r.status_code == 200 and r.json()["chunks"] >= 1
    hits = client.post("/api/policy/search", json={"query": "hold payment missed filings"}, headers=ap).json()["hits"]
    assert hits and hits[0]["source"] == "company policy" and "hold payment" in hits[0]["text"]
    assert client.get("/api/policy/documents", headers=hdr(client, "executive@a.test")).json()[0]["title"] == "Vendor handling note"


def test_only_the_approver_uploads_documents(client):
    body = {"title": "x", "text": "Section 1. y."}
    assert client.post("/api/policy/documents", json=body, headers=hdr(client, "executive@a.test")).status_code == 403
    assert client.post("/api/policy/documents", json={"title": "x", "text": ""}, headers=hdr(client, "approver@a.test")).status_code == 422


def test_one_tenant_never_sees_anothers_policy_documents_answers_or_versions(client):
    a, b = hdr(client, "approver@a.test"), hdr(client, "approver@b.test")
    client.post("/api/policy/documents", json={"title": "A only", "text": "Section 1. Secret tolerance of the first company is large."}, headers=a)
    put(client, "approver@a.test", {"value_tolerance_rupees": 99})
    assert client.post("/api/policy/search", json={"query": "secret tolerance first company"}, headers=b).json()["hits"] == []
    assert client.get("/api/policy/documents", headers=b).json() == []
    assert view(client, "approver@b.test")["entries"] == {} and client.get("/api/policy/versions", headers=b).json() == []
    with connect() as conn:  # the law search and the citation check do not reach it either
        assert store.search(conn, "secret tolerance first company", None, "hybrid", 5) == []
        cid = conn.execute("select c.id from chunk c join source_doc d on d.id = c.doc_id where d.tenant_id = 1").fetchone()["id"]
        assert not store.verify_citations(conn, [{"chunk_id": cid}])["ok"]
        assert not store.verify_citations(conn, [{"chunk_id": cid}], tenant_id=2)["ok"]
        assert store.verify_citations(conn, [{"chunk_id": cid}], tenant_id=1)["ok"]
    assert all(d["title"] != "A only" for d in client.get("/api/law/documents", headers=b).json())


def test_the_same_policy_text_in_two_tenants_stays_separate(client):
    for who in ("approver@a.test", "approver@b.test"):
        assert client.post("/api/policy/documents", json={"title": "Same", "text": "Section 1. Identical wording about vendor holds."}, headers=hdr(client, who)).status_code == 200
    with connect() as conn:
        assert conn.execute("select count(*) as n from source_doc where title = 'Same'").fetchone()["n"] == 2


def test_replacing_a_document_removes_the_old_text_from_search_and_a_reindex_keeps_the_rest(client):
    ap = hdr(client, "approver@a.test")
    client.post("/api/policy/documents", json={"title": "Vendor note", "text": "Section 1. Hold payment for vendors with missed filings."}, headers=ap)
    client.post("/api/policy/documents", json={"title": "Other note", "text": "Section 1. Repairs go to the repairs ledger."}, headers=ap)
    client.post("/api/policy/documents", json={"title": "Vendor note", "text": "Section 1. Chase vendors with missed filings every week."}, headers=ap)
    texts = [h["text"] for h in client.post("/api/policy/search", json={"query": "vendors with missed filings"}, headers=ap).json()["hits"]]
    assert any("Chase vendors" in t for t in texts) and not any("Hold payment" in t for t in texts)
    assert any("Repairs go" in h["text"] for h in client.post("/api/policy/search", json={"query": "repairs ledger"}, headers=ap).json()["hits"])
    assert client.post("/api/law/reindex", headers=hdr(client, "executive@a.test")).status_code == 403
    r = client.post("/api/law/reindex", headers=hdr(client, "ca@a.test"))
    assert r.status_code == 200 and r.json()["policy"] >= 2
