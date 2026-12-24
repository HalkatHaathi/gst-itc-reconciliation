import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.main import app
from app.match.run import run_matching
from app.world.scorer import probable_tier_report


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def restore_state():
    """Decisions and settings change shared data; put them back so other test files see the starting state."""
    yield
    with connect() as conn:
        conn.execute("delete from match_proposal where state <> 'pending'")
        conn.execute("delete from match_settings")
        for t in conn.execute("select id from tenant").fetchall():
            run_matching(conn, t["id"])


def headers(client, email):
    token = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {token}"}


def queue(client, h, **params):
    mid = client.get("/api/months", headers=h).json()[0]["id"]
    return mid, client.get(f"/api/months/{mid}/review-queue", params=params, headers=h).json()


def summary(client, h, mid):
    return client.get(f"/api/months/{mid}/exceptions", headers=h).json()["summary"]


def test_the_number_format_cases_are_queued_for_review_with_their_tier(client):
    h = headers(client, "executive@a.test")
    _, q = queue(client, h)
    assert q["counts"] == {"pending": 41, "confirmed": 0, "rejected": 0}
    assert q["metrics"] == {"queue_size_per_1000_invoices": 50.5, "human_change_rate": None}
    tiers = {}
    for i in q["items"]:
        tiers[i["tier"]] = tiers.get(i["tier"], 0) + 1
        assert i["book"]["invoice_no"] != i["portal"]["invoice_no"] and i["evidence"]["reason"]
    assert tiers == {"normalised_number": 35, "value_date": 6}


def test_proposals_are_not_pairs_until_a_person_confirms(client):
    h = headers(client, "executive@a.test")
    mid, _ = queue(client, h)
    assert summary(client, h, mid)["reconciled"] == 715  # the 41 proposals have not changed any status


def test_confirm_pairs_the_records_and_is_audited_with_the_reviewer(client):
    ex, ap = headers(client, "executive@a.test"), headers(client, "approver@a.test")
    mid, q = queue(client, ex)
    first = q["items"][0]
    r = client.post(f"/api/proposals/{first['id']}/decision", json={"decision": "confirm"}, headers=ex)
    assert r.status_code == 200 and r.json()["state"] == "confirmed"
    assert summary(client, ex, mid) == {"reconciled": 716, "mismatched": 24, "only_in_books": 72, "only_on_portal": 40, "mismatch_in_period": 0}
    _, after = queue(client, ex)
    done = next(i for i in after["items"] if i["id"] == first["id"])
    assert done["state"] == "confirmed" and done["reviewed_by"] == "executive@a.test"
    events = client.get("/api/audit", params={"object_type": "proposal", "object_id": first["id"]}, headers=ap).json()
    assert events[0]["action"] == "match.confirm" and events[0]["actor_email"] == "executive@a.test"
    assert events[0]["before"] == {"state": "pending"} and events[0]["after"]["state"] == "confirmed"
    # Pending ids stay valid after another decision, and a confirmed pair survives a fresh run.
    assert client.post(f"/api/months/{mid}/match", headers=ex).json()["summary"]["reconciled"] == 716
    assert after["counts"] == {"pending": 40, "confirmed": 1, "rejected": 0}


def test_reject_keeps_the_records_unpaired_and_is_never_proposed_again(client):
    ex = headers(client, "executive@a.test")
    mid, q = queue(client, ex)
    target = q["items"][0]
    assert client.post(f"/api/proposals/{target['id']}/decision", json={"decision": "reject"}, headers=ex).status_code == 200
    assert summary(client, ex, mid)["reconciled"] == 715
    client.post(f"/api/months/{mid}/match", headers=ex)
    _, after = queue(client, ex)
    assert after["counts"] == {"pending": 40, "confirmed": 0, "rejected": 1}
    assert after["metrics"]["human_change_rate"] == 1.0
    assert all(i["state"] != "pending" for i in after["items"] if i["id"] == target["id"])


def test_decisions_are_role_checked_final_and_tenant_scoped(client):
    ex, ca, b = headers(client, "executive@a.test"), headers(client, "ca@a.test"), headers(client, "executive@b.test")
    _, q = queue(client, ex)
    pid = q["items"][0]["id"]
    assert client.post(f"/api/proposals/{pid}/decision", json={"decision": "confirm"}, headers=ca).status_code == 403
    assert client.post(f"/api/proposals/{pid}/decision", json={"decision": "confirm"}, headers=b).status_code == 404
    assert client.post(f"/api/proposals/{pid}/decision", json={"decision": "maybe"}, headers=ex).status_code == 422
    assert client.post(f"/api/proposals/{pid}/decision", json={"decision": "confirm"}, headers=ex).status_code == 200
    assert client.post(f"/api/proposals/{pid}/decision", json={"decision": "reject"}, headers=ex).status_code == 409


def test_tolerances_are_explicit_settings_that_change_the_proposals(client):
    ex, ap, ca = headers(client, "executive@a.test"), headers(client, "approver@a.test"), headers(client, "ca@a.test")
    mid, _ = queue(client, ex)
    s = client.get("/api/match-settings", headers=ex).json()
    assert (s["value_abs"], s["value_pct"], s["date_days"], s["tiers"]) == ("1.00", "0.0050", 3, ["normalised_number", "value_date", "gstin_fix"])
    assert client.put("/api/match-settings", json={**s, "tiers": []}, headers=ex).status_code == 403
    for bad in ({"value_abs": "-1"}, {"value_pct": "0.5"}, {"date_days": 99}, {"tiers": ["magic"]}):
        assert client.put("/api/match-settings", json={**s, **bad}, headers=ap).status_code == 422
    r = client.put("/api/match-settings", json={**s, "tiers": ["normalised_number"]}, headers=ca)
    assert r.status_code == 200 and r.json()["tiers"] == ["normalised_number"]
    client.post(f"/api/months/{mid}/match", headers=ex)
    assert queue(client, ex)[1]["counts"]["pending"] == 35  # the six value-and-date proposals are gone
    other = client.get("/api/match-settings", headers=headers(client, "executive@b.test")).json()
    assert other["tiers"] == ["normalised_number", "value_date", "gstin_fix"]
    event = client.get("/api/audit", params={"object_type": "match_settings"}, headers=ap).json()[0]
    assert event["action"] == "match.settings" and event["before"]["tiers"] != event["after"]["tiers"]


def test_proposals_against_the_planted_truth():
    with connect() as conn:
        tid = conn.execute("select id from tenant where name = 'Demo A'").fetchone()["id"]
        report = probable_tier_report(conn, tid)
    assert report["planted"] == 41 and report["found"] == 41 and report["recall"] == 1.0
    assert report["precision"] == 1.0 and report["wrong"] == {}
