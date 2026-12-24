import json
from datetime import date

import httpx
import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.eligibility import blocked, classify, evalset, narrations
from app.eligibility.categories import CATEGORIES, norm_ledger
from app.law import store
from app.main import app
from app.rules import table
from app.rules.table import Rule


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def clean(client, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    wipe()
    yield
    classify.choose_category = ORIG_CHOOSE
    wipe()


def wipe():
    with connect() as conn:
        conn.execute("delete from eligibility_result")
        conn.execute("delete from expense_category_map")
        conn.execute("delete from policy_version")
        conn.execute("delete from source_doc where kind = 'eligibility-test'")
        conn.execute("delete from rule")
        table.seed(conn)
        store.reindex(conn, "law")


def hdr(client, email):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def verify(client, value):
    ca = hdr(client, "ca@a.test")
    rid = next(r["id"] for r in client.get("/api/rules", headers=ca).json() if r["key"] == "blocked_credit_list_17_5")
    assert client.post(f"/api/rules/{rid}/resolve", json={"outcome": "revised", "source_checked": "test", "new_value": value}, headers=ca).status_code == 200


def month(client, h):
    return next(m["id"] for m in client.get("/api/months", headers=h).json() if m["period"] == "2026-11")


def run(client, who="executive@a.test"):
    h = hdr(client, who)
    r = client.post(f"/api/months/{month(client, h)}/eligibility/run", headers=h)
    assert r.status_code == 200, r.text
    return r.json(), client.get(f"/api/months/{month(client, h)}/eligibility", params={"limit": 1000}, headers=h).json()


ORIG_CHOOSE = classify.choose_category


def force_category(category, p=0.97, seen=None):
    """Makes the classifier always answer `category`; `seen` collects what it was asked."""
    def fake(ledger, narration):
        if seen is not None:
            seen.append({"ledger": ledger, "narration": narration})
        return {"category": category, "p": p, "route": "local", "source": "local model", "reason": ""}
    classify.choose_category = fake


# ---- the data and the baselines ----

def test_the_narration_data_covers_every_class_and_is_reproducible():
    a, b = narrations.generate(5, 100), narrations.generate(5, 100)
    assert a == b and {r["label"] for r in a} == set(CATEGORIES)
    assert {r["tag"] for r in narrations.SHIFTED} == {"en", "hi_en", "abbr"} and len(narrations.SHIFTED) == 60


def test_the_shifted_set_shares_no_line_with_training():
    train = {(r["narration"].lower()) for r in narrations.split("train")}
    assert not train & {r["narration"].lower() for r in narrations.SHIFTED}


def test_the_report_gives_accuracy_and_calibration_on_heldout_and_shifted_including_hindi_english_and_abbreviations():
    rep = evalset.baselines()
    for name in ("heldout", "shifted"):
        s = rep["sets"][name]
        assert set(s) == {"keyword", "tfidf"}
        assert set(s["tfidf"]["by_tag"]) == {"en", "hi_en", "abbr"} and s["tfidf"]["by_tag"]["hi_en"]["n"] > 0 and s["tfidf"]["by_tag"]["abbr"]["n"] > 0
        assert "ece" in s["tfidf"]["calibration"] and s["tfidf"]["calibration"]["bins"] and "calibration" not in s["keyword"]
        assert set(s["tfidf"]["by_class"]) == set(CATEGORIES)
    assert rep["sets"]["shifted"]["tfidf"]["accuracy"] < rep["sets"]["heldout"]["tfidf"]["accuracy"]  # the shifted set is the harder one


def test_the_eval_endpoints_are_for_approver_or_ca(client):
    assert client.get("/api/eligibility/eval", headers=hdr(client, "executive@a.test")).status_code == 403
    assert "shifted" in client.get("/api/eligibility/eval", headers=hdr(client, "ca@a.test")).json()["sets"]


# ---- the rule, applied ----

BLOCKED_LIST = Rule("blocked_credit_list_17_5", "Verified", {"categories": ["MOTOR_VEHICLE", "FOOD_BEVERAGE"]}, "")
UNCHECKED = Rule("blocked_credit_list_17_5", "Needs CA", None, "not settled")


def test_a_listed_category_is_blocked_and_a_confirmed_one_is_verified():
    r = blocked.apply("MOTOR_VEHICLE", "tenant mapping", BLOCKED_LIST)
    assert r["outcome"] == "blocked" and r["state"] == "Verified"
    r = blocked.apply("MOTOR_VEHICLE", "local model", BLOCKED_LIST)
    assert r["outcome"] == "blocked" and r["state"] == "Unverified lead" and any("proposal" in x for x in r["reasons"])
    assert blocked.apply("CLUB_MEMBERSHIP", "policy mapping", BLOCKED_LIST)["outcome"] == "not_blocked"
    assert blocked.apply("NONE", "policy mapping", BLOCKED_LIST)["outcome"] == "not_blocked"


def test_while_the_list_is_not_verified_every_result_carries_its_state_and_a_listed_category_is_not_concluded():
    r = blocked.apply("MOTOR_VEHICLE", "tenant mapping", UNCHECKED)
    assert r["outcome"] == "unconfirmed" and r["state"] == "Needs CA"
    assert blocked.apply("NONE", "tenant mapping", UNCHECKED)["state"] == "Needs CA"
    assert blocked.apply("UNKNOWN", "local model", UNCHECKED)["outcome"] == "needs_category"
    odd = Rule("blocked_credit_list_17_5", "Verified", {"unexpected": 1}, "")
    assert blocked.apply("MOTOR_VEHICLE", "tenant mapping", odd)["state"] == "Could not check"


# ---- a month ----

def test_without_a_key_the_local_model_proposes_and_every_result_carries_the_rule_state(client):
    out, v = run(client)
    assert out["records"] == len(v["items"]) or out["records"] > 0
    assert v["rule"]["state"] == "Standard rule"
    assert all(i["state"] != "Verified" and i["rule_state"] == "Standard rule" and i["rule_key"] == "blocked_credit_list_17_5" for i in v["items"])
    assert {i["category_source"] for i in v["items"]} == {"local model"} and "proposal" in v["note"]
    assert all(i["outcome"] in ("not_blocked", "blocked", "needs_category") for i in v["items"])
    assert out["model_questions"] <= 6  # one question per distinct ledger and narration, not per invoice


def test_the_model_only_sees_the_ledger_and_the_narration(client):
    seen: list = []
    force_category("MOTOR_VEHICLE", seen=seen)
    import os
    os.environ["OPENROUTER_API_KEY"] = "test-key"
    try:
        run(client)
    finally:
        os.environ["OPENROUTER_API_KEY"] = ""
    assert seen
    with connect() as conn:
        names = {r["supplier_name"] for r in conn.execute("select distinct supplier_name from book_record where tenant_id = 1").fetchall()}
        gst = {r["supplier_gstin"] for r in conn.execute("select distinct supplier_gstin from book_record where tenant_id = 1").fetchall()}
    blob = json.dumps(seen)
    assert not any(n in blob for n in names) and not any(g in blob for g in gst)
    assert all(set(b) == {"ledger", "narration"} for b in seen)


def test_a_model_proposal_is_used_when_nothing_is_confirmed_and_is_marked_as_a_proposal(client):
    force_category("MOTOR_VEHICLE")
    import os
    os.environ["OPENROUTER_API_KEY"] = "test-key"
    try:
        verify(client, {"categories": ["MOTOR_VEHICLE"]})
        _, v = run(client)
    finally:
        os.environ["OPENROUTER_API_KEY"] = ""
    assert {i["category"] for i in v["items"]} == {"MOTOR_VEHICLE"} and {i["category_source"] for i in v["items"]} == {"local model"}
    assert {i["outcome"] for i in v["items"]} == {"blocked"} and {i["state"] for i in v["items"]} == {"Unverified lead"}


def test_a_tenants_confirmed_mapping_beats_the_models_proposal(client):
    force_category("MOTOR_VEHICLE")
    import os
    os.environ["OPENROUTER_API_KEY"] = "test-key"
    try:
        verify(client, {"categories": ["MOTOR_VEHICLE"]})
        ex = hdr(client, "executive@a.test")
        assert client.put("/api/eligibility/mappings", json={"ledger": "  raw MATERIALS ", "category": "NONE", "note": "Production inputs"}, headers=ex).status_code == 200
        _, v = run(client)
    finally:
        os.environ["OPENROUTER_API_KEY"] = ""
    raw = [i for i in v["items"] if i["ledger"] == "Raw materials"]
    other = [i for i in v["items"] if i["ledger"] != "Raw materials"]
    assert raw and all(i["category"] == "NONE" and i["category_source"] == "tenant mapping" and i["state"] == "Verified" and i["outcome"] == "not_blocked" for i in raw)
    assert other and all(i["category"] == "MOTOR_VEHICLE" and i["category_source"] == "local model" for i in other)


def test_a_confirmed_mapping_beats_a_policy_mapping_which_beats_the_model(client):
    force_category("MOTOR_VEHICLE")
    import os
    os.environ["OPENROUTER_API_KEY"] = "test-key"
    try:
        client.put("/api/policy", json={"answers": {"ledger_category_map": {"Freight": "FOOD_BEVERAGE", "Packing materials": "NONE", "Not a category": "Staff welfare"}}, "reason": "t"}, headers=hdr(client, "approver@a.test"))
        client.put("/api/eligibility/mappings", json={"ledger": "Freight", "category": "CLUB_MEMBERSHIP"}, headers=hdr(client, "approver@a.test"))
        _, v = run(client)
    finally:
        os.environ["OPENROUTER_API_KEY"] = ""
    by = {}
    for i in v["items"]:
        by.setdefault(i["ledger"], set()).add((i["category"], i["category_source"]))
    assert by["Freight"] == {("CLUB_MEMBERSHIP", "tenant mapping")}
    assert by["Packing materials"] == {("NONE", "policy mapping")}
    assert by["Raw materials"] == {("MOTOR_VEHICLE", "local model")}


def test_a_mapping_needs_a_known_category_and_is_audited_and_tenants_are_separate(client):
    ex = hdr(client, "executive@a.test")
    assert client.put("/api/eligibility/mappings", json={"ledger": "Freight", "category": "SPACESHIPS"}, headers=ex).status_code == 422
    client.put("/api/eligibility/mappings", json={"ledger": "Freight", "category": "NONE"}, headers=ex)
    client.put("/api/eligibility/mappings", json={"ledger": "Freight", "category": "FOOD_BEVERAGE"}, headers=ex)
    ev = [e for e in client.get("/api/audit", params={"object_type": "expense_category_map"}, headers=hdr(client, "approver@a.test")).json() if e["action"] == "eligibility.map"]
    assert ev[0]["role"] == "executive" and ev[0]["before"]["category"] == "NONE" and ev[0]["after"]["category"] == "FOOD_BEVERAGE"
    assert client.get("/api/eligibility/mappings", headers=hdr(client, "executive@b.test")).json()["confirmed"] == []
    assert norm_ledger("  Freight  ") == norm_ledger("freight")


def test_running_again_replaces_the_months_results(client):
    run(client)
    out, v = run(client)
    assert len(v["items"]) == out["records"]


def test_another_tenant_cannot_see_or_run_this_month(client):
    a = hdr(client, "executive@a.test")
    mid = month(client, a)
    b = hdr(client, "executive@b.test")
    assert client.get(f"/api/months/{mid}/eligibility", headers=b).status_code == 404
    assert client.post(f"/api/months/{mid}/eligibility/run", headers=b).status_code == 404


# ---- citations ----

LAW = "Section 1. Credit is not available for motor vehicles, food and beverages, club memberships and construction of buildings."


def put_law(client):
    with connect() as conn:
        store.ingest(conn, url="https://www.cbic-gst.gov.in/eligibility-test", kind="eligibility-test", title="Test law text", text=LAW, effective_from=date(2017, 7, 1), effective_to=None)


def test_a_listed_category_cites_a_stored_passage_that_resolves(client):
    put_law(client)
    force_category("MOTOR_VEHICLE")
    import os
    os.environ["OPENROUTER_API_KEY"] = "test-key"
    try:
        _, v = run(client)
    finally:
        os.environ["OPENROUTER_API_KEY"] = ""
    c = v["items"][0]["citation"]
    assert c and c["title"] == "Test law text"
    with connect() as conn:
        assert store.verify_citations(conn, [{"chunk_id": c["chunk_id"], "quote": c["quote"]}], date(2026, 11, 30))["ok"]


def test_with_no_law_text_stored_there_is_no_citation_and_the_result_says_so(client):
    force_category("MOTOR_VEHICLE")
    import os
    os.environ["OPENROUTER_API_KEY"] = "test-key"
    try:
        _, v = run(client)
    finally:
        os.environ["OPENROUTER_API_KEY"] = ""
    assert all(i["citation"] is None and any("nothing to cite" in r for r in i["reasons"]) for i in v["items"])


def test_a_citation_that_does_not_resolve_is_a_hard_failure_for_that_result(client, monkeypatch):
    put_law(client)
    real = store.search
    monkeypatch.setattr(store, "search", lambda *a, **k: [{**h, "chunk_id": 999999999} for h in real(*a, **k)])
    force_category("MOTOR_VEHICLE")
    import os
    os.environ["OPENROUTER_API_KEY"] = "test-key"
    try:
        _, v = run(client)
    finally:
        os.environ["OPENROUTER_API_KEY"] = ""
    assert {i["outcome"] for i in v["items"]} == {"needs_person"} and all(i["citation"] is None and i["state"] == "Could not check" for i in v["items"])
