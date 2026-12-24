import re
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.main import app
from app.rules import table

STANDARD = {"section_16_4_deadline", "blocked_credit_list_17_5", "rule_37_days"}
NEEDS_CA = {"gst_rates_post_2025_09", "itc_locking_gstr3b", "claim_comparison_threshold", "ims_cutoff_day", "ims_credit_note_pending", "rule_37a_cutoff", "rcm_notified_services", "rcm_section_9_4", "capital_goods_months", "eway_threshold", "notice_reply_days", "tax_split_by_state", "isd_common_services_from"}
LEAD = "return_changes_2027_04"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def reseed():
    yield
    with connect() as conn:
        conn.execute("delete from rule")
        table.seed(conn)


def hdr(client, email):
    token = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {token}"}


def rules_by_key(client, h):
    return {r["key"]: r for r in client.get("/api/rules", headers=h).json()}


def test_standard_rules_name_their_official_page_and_everything_else_ships_without_a_value(client):
    r = rules_by_key(client, hdr(client, "executive@a.test"))
    assert {k for k, v in r.items() if v["state"] == "Needs CA"} == NEEDS_CA
    assert r[LEAD]["state"] == "Unverified lead"
    assert not any(v["state"] == "Verified" for v in r.values())
    assert {k for k, v in r.items() if v["state"] == "Standard rule"} == STANDARD == set(table.STANDARD)
    assert all((v["value"] is None) == (k not in STANDARD) for k, v in r.items()), "no law value is invented"
    for k in STANDARD:
        assert r[k]["source_url"].startswith("https://taxinformation.cbic.gov.in/") and "Not checked by a CA" in r[k]["reason"] and table.READ_ON in r[k]["reason"]


def test_the_queue_lists_every_unverified_row_with_reason_owner_and_source(client):
    q = client.get("/api/verification-queue", headers=hdr(client, "executive@a.test")).json()
    assert {i["key"] for i in q} == NEEDS_CA | STANDARD | {LEAD}
    for i in q:
        assert i["reason"] and i["check_by"] == "ca" and i["source_url"].startswith("https://") and i["description"]


def test_only_a_ca_can_resolve_a_row(client):
    rid = rules_by_key(client, hdr(client, "ca@a.test"))["section_16_4_deadline"]["id"]
    body = {"outcome": "confirmed", "source_checked": "CBIC circular, para 3"}
    for who in ("executive@a.test", "approver@a.test"):
        assert client.post(f"/api/rules/{rid}/resolve", json=body, headers=hdr(client, who)).status_code == 403
    assert rules_by_key(client, hdr(client, "ca@a.test"))["section_16_4_deadline"]["state"] == "Standard rule"


def test_confirming_a_row_with_no_value_is_refused(client):
    ca = hdr(client, "ca@a.test")
    rid = rules_by_key(client, ca)["rule_37a_cutoff"]["id"]
    r = client.post(f"/api/rules/{rid}/resolve", json={"outcome": "confirmed", "source_checked": "s"}, headers=ca)
    assert r.status_code == 422 and "Revised" in r.text
    assert rules_by_key(client, ca)["rule_37a_cutoff"]["state"] == "Needs CA"


def test_confirming_records_name_date_and_source_and_is_audited(client):
    ca = hdr(client, "ca@a.test")
    rid = rules_by_key(client, ca)["section_16_4_deadline"]["id"]
    assert client.post(f"/api/rules/{rid}/resolve", json={"outcome": "confirmed"}, headers=ca).status_code == 422
    assert client.post(f"/api/rules/{rid}/resolve", json={"outcome": "confirmed", "source_checked": "  "}, headers=ca).status_code == 422
    r = client.post(f"/api/rules/{rid}/resolve", json={"outcome": "confirmed", "source_checked": "CBIC circular, para 3", "note": "date as stated"}, headers=ca)
    assert r.status_code == 200
    rid = r.json()["id"]  # the company's own copy; the shared row stays as it was
    row = rules_by_key(client, ca)["section_16_4_deadline"]
    assert row["state"] == "Verified" and row["verified_by"] == "ca@a.test" and row["verified_at"][:10] == date.today().isoformat()
    assert row["verified_source"] == "CBIC circular, para 3"
    assert "section_16_4_deadline" not in {i["key"] for i in client.get("/api/verification-queue", headers=ca).json()}
    ev = client.get("/api/audit", params={"object_type": "rule", "object_id": rid}, headers=hdr(client, "approver@a.test")).json()[0]
    assert ev["action"] == "rule.confirmed" and ev["actor_email"] == "ca@a.test" and ev["after"]["state"] == "Verified"
    assert client.post(f"/api/rules/{rid}/resolve", json={"outcome": "confirmed", "source_checked": "x"}, headers=ca).status_code == 409


def test_revising_replaces_the_value_and_keeps_the_old_one_in_history(client):
    ca = hdr(client, "ca@a.test")
    rid = rules_by_key(client, ca)["itc_locking_gstr3b"]["id"]
    assert client.post(f"/api/rules/{rid}/resolve", json={"outcome": "revised", "source_checked": "s"}, headers=ca).status_code == 422
    r = client.post(f"/api/rules/{rid}/resolve", json={"outcome": "revised", "source_checked": "Portal notice 12", "new_value": {"locked": True}}, headers=ca)
    assert r.status_code == 200
    row = rules_by_key(client, ca)["itc_locking_gstr3b"]
    assert row["value"] == {"locked": True} and row["state"] == "Verified"
    hist = client.get(f"/api/rules/{rid}/history", headers=ca).json()
    assert hist[0]["outcome"] == "revised" and hist[0]["old_value"] is None and hist[0]["new_value"] == {"locked": True} and hist[0]["by"] == "ca@a.test"


def test_rejecting_retires_the_row_and_takes_it_off_the_queue(client):
    ca = hdr(client, "ca@a.test")
    rid = rules_by_key(client, ca)[LEAD]["id"]
    assert client.post(f"/api/rules/{rid}/resolve", json={"outcome": "rejected", "note": "not law"}, headers=ca).status_code == 200
    assert LEAD not in rules_by_key(client, ca) and LEAD not in {i["key"] for i in client.get("/api/verification-queue", headers=ca).json()}
    assert client.get(f"/api/rules/{rid}/history", headers=ca).json()[0]["outcome"] == "rejected"


def test_nothing_but_a_ca_resolution_can_produce_verified(client):
    with connect() as conn:
        with pytest.raises(Exception):
            conn.execute("update rule set state = 'Verified' where key = 'section_16_4_deadline'")  # no verifier recorded


def test_lookup_reports_state_and_is_usable_only_when_standard_or_verified():
    today = date.today()
    with connect() as conn:
        t = conn.execute("select id from tenant order by id limit 1").fetchone()["id"]
        needs = table.lookup(conn, "rule_37a_cutoff", today, t)
        assert needs.state == "Needs CA" and not needs.usable
        r = table.lookup(conn, "section_16_4_deadline", today, t)
        assert r.state == "Standard rule" and r.usable
        assert table.lookup(conn, "no_such_rule", today, t).state == "Could not check"
        conn.execute("update rule set effective_to = %s where key = %s", (today - timedelta(days=1), "section_16_4_deadline"))
        assert table.lookup(conn, "section_16_4_deadline", today, t).state == "Stale"
        conn.execute("update rule set effective_to = null, state = 'Verified', verified_by = 1, verified_at = now(), verified_source = 's', value = '5' where key = 'section_16_4_deadline'")
        v = table.lookup(conn, "section_16_4_deadline", today, t)
        assert v.usable and v.value == 5
        assert table.lookup(conn, "section_16_4_deadline", date(2000, 1, 1), t).state == "Could not check"


def test_no_law_value_is_hard_coded_in_the_code():
    """Deadlines, day counts and lists belong in the rule table. Descriptive taxonomy text and the data generator are exempt."""
    exempt = {"taxonomy.py", "generate.py", "table.py", "full.py", "fixture.py"}
    pattern = re.compile(r"\b180\b|\b45[,]?000\b|\bnovember\b|\b30th\b|16\s*\(\s*4\s*\)|17\s*\(\s*5\s*\)|rule\s*37|rule\s*88\s*d", re.I)
    hits = []
    for f in Path(table.__file__).parents[1].rglob("*.py"):
        if f.name in exempt:
            continue
        for n, line in enumerate(f.read_text().splitlines(), 1):
            if pattern.search(line):
                hits.append(f"{f.name}:{n}: {line.strip()}")
    assert hits == []
