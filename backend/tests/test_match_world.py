import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.main import app
from app.world.scorer import exact_tier_report


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def headers(client, email):
    token = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {token}"}


def month_id(client, h):
    return client.get("/api/months", headers=h).json()[0]["id"]


def test_five_statuses_on_the_synthetic_month(client):
    h = headers(client, "executive@a.test")
    body = client.get(f"/api/months/{month_id(client, h)}/exceptions", headers=h).json()
    # 812 books, 780 on the portal: 715 clean, 24 value differences, 32 late filers, 41 number-format cases (unpaired until ticket 5).
    assert body["summary"] == {"reconciled": 715, "mismatched": 24, "only_in_books": 73, "only_on_portal": 41, "mismatch_in_period": 0}
    assert len(body["items"]) == 24 + 73 + 41
    assert {i["status"] for i in body["items"]} == {"mismatched", "only_in_books", "only_on_portal"}


def test_exceptions_show_the_raw_text_and_the_partner(client):
    h = headers(client, "executive@a.test")
    body = client.get(f"/api/months/{month_id(client, h)}/exceptions", params={"status": "mismatched", "side": "book"}, headers=h).json()
    item = body["items"][0]
    assert item["invoice_no"] and item["gstin"] and item["partner_invoice_no"] == item["invoice_no"]
    assert item["taxable"] != item["partner_taxable"] and item["features"]["deltas"]


def test_exact_tier_precision_is_perfect_and_recall_is_total_on_the_synthetic_month():
    with connect() as conn:
        tid = conn.execute("select id from tenant where name = 'Demo A'").fetchone()["id"]
        report = exact_tier_report(conn, tid)
    assert report["precision"] == 1.0 and report["recall"] == 1.0
    assert report["by_cause"]["INV_VALUE_DIFF"] == {"mismatched": 24}
    assert report["by_cause"]["SUP_LATE_FILING"] == {"only_in_books": 32}
    assert report["by_cause"]["INV_NUMBER_FORMAT"] == {"only_in_books": 41}  # not an exact match: ticket 5 recovers these


def test_other_tenant_cannot_read_or_run_matching(client):
    a = headers(client, "executive@a.test")
    b = headers(client, "executive@b.test")
    a_month = month_id(client, a)
    assert client.get(f"/api/months/{a_month}/exceptions", headers=b).status_code == 404
    assert client.post(f"/api/months/{a_month}/match", headers=b).status_code == 404
    assert client.get("/api/months/999999/exceptions", headers=a).status_code == 404


def test_running_matching_is_role_checked_idempotent_and_audited(client):
    ca = headers(client, "ca@a.test")
    ex = headers(client, "executive@a.test")
    mid = month_id(client, ex)
    assert client.post(f"/api/months/{mid}/match", headers=ca).status_code == 403
    first = client.get(f"/api/months/{mid}/exceptions", headers=ex).json()["summary"]
    r = client.post(f"/api/months/{mid}/match", headers=ex)
    assert r.status_code == 200 and r.json()["summary"] == first
    events = client.get("/api/audit", params={"object_type": "month"}, headers=headers(client, "approver@a.test")).json()
    event = next(e for e in events if e["action"] == "match.run" and e["actor_email"] == "executive@a.test")
    assert event["before"] == event["after"] == first
