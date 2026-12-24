import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.main import app
from app.slots import llm

RUNBOOK = (Path(__file__).resolve().parent.parent / "RUNBOOK.md").read_text()
APP = Path(__file__).resolve().parent.parent / "app"


def test_every_environment_variable_the_code_reads_is_in_the_runbook():
    names = set()
    for f in APP.rglob("*.py"):
        names |= set(re.findall(r"environ(?:\.get)?[\[(]\s*[\"']([A-Z][A-Z_]+)[\"']", f.read_text()))
    assert {"SECRET_KEY", "DATABASE_URL"} <= names
    missing = [n for n in sorted(names) if f"`{n}`" not in RUNBOOK]
    assert not missing, missing


def test_the_runbook_covers_secrets_backups_upgrade_rollback_and_monitoring():
    for heading in ("## 4. Secrets handling", "## 5. Backups", "## 6. Upgrade and rollback", "## 7. Monitoring", "## 9. Before real data"):
        assert heading in RUNBOOK
    for word in ("pg_dump", "pg_restore", "Rollback", "Cost caps", "Queue sizes", "Calibration drift", "/api/ops/status", "/api/ops/caps", "not production-hardened"):
        assert word in RUNBOOK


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
        conn.execute("delete from ops_setting")
        conn.execute("delete from slot_call where purpose = 'ops_test'")
        conn.execute("delete from chase_message")


def hdr(client, email="approver@a.test"):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def test_status_is_for_approvers_and_cas_and_names_what_to_watch(client):
    assert client.get("/api/ops/status", headers=hdr(client, "executive@a.test")).status_code == 403
    r = client.get("/api/ops/status", headers=hdr(client)).json()
    assert {"limits", "slots_24h", "queues", "calibration", "alerts", "alert_levels", "rules_not_verified"} <= set(r)
    assert set(r["queues"]) == {"intake_rows_to_review", "match_proposals_pending", "chase_messages_awaiting_approval", "notice_replies_not_ready", "notices_due_within_3_days"}
    assert "Defaults" in r["alert_levels"]["note"] and "fitted_for" in r["calibration"]


def test_caps_are_validated_audited_and_private(client):
    ap = hdr(client)
    assert client.put("/api/ops/caps", json={"daily_slot_calls": -1}, headers=ap).status_code == 422
    assert client.put("/api/ops/caps", json={"daily_slot_calls": 50}, headers=hdr(client, "executive@a.test")).status_code == 403
    assert client.put("/api/ops/caps", json={"daily_slot_calls": 50}, headers=ap).status_code == 200
    assert client.get("/api/ops/status", headers=ap).json()["limits"] == {"daily_slot_calls": 50}
    assert client.get("/api/ops/status", headers=hdr(client, "approver@b.test")).json()["limits"] == {"daily_slot_calls": None}
    with connect() as conn:
        assert conn.execute("select count(*)::int as n from audit_event where action = 'ops.caps'").fetchone()["n"] >= 1


def test_a_queue_alert_and_a_near_limit_alert_appear(client):
    ap = hdr(client)
    with connect() as conn:
        for _ in range(9):
            conn.execute("insert into slot_call (tenant_id, slot, provider, model, model_version, purpose, ok, latency_ms) values (1, 'small', 'x', 'm', 'v', 'ops_test', true, 5)")
        conn.execute("insert into slot_call (tenant_id, slot, provider, model, model_version, purpose, ok, latency_ms, error) values (1, 'small', 'x', 'm', 'v', 'ops_test', false, 5, 'e')")
        for _ in range(4):
            conn.execute("insert into slot_call (tenant_id, slot, provider, model, model_version, purpose, ok, latency_ms, error) values (1, 'strong', 'x', 'm', 'v', 'ops_test', false, 5, 'e')")
    client.put("/api/ops/caps", json={"daily_slot_calls": 14}, headers=ap)
    r = client.get("/api/ops/status", headers=ap).json()
    assert any("Model calls today" in a for a in r["alerts"]) and r["slots_24h"]["small"]["errors"] == 1
    assert r["slot_calls_today"] >= 14


def test_a_slot_call_cap_stops_new_calls_and_says_why(client):
    with connect() as conn:
        conn.execute("insert into slot_call (tenant_id, slot, provider, model, model_version, purpose, ok, latency_ms) values (1, 'small', 'x', 'm', 'v', 'ops_test', true, 5)")
        conn.execute("insert into ops_setting (tenant_id, daily_slot_calls) values (1, 0)")
        conn.execute("insert into model_slot (tenant_id, slot, provider, model, key_cipher, capability_ok, enabled) values (1, 'small', 'openai', 'm', 'x', true, true) on conflict (tenant_id, slot) do update set enabled = true, capability_ok = true")
        try:
            with pytest.raises(llm.SlotUnavailable, match="daily limit"):
                llm.complete(conn, 1, "small", [{"role": "user", "content": "hi"}], "ops_test")
        finally:
            conn.execute("delete from model_slot where tenant_id = 1 and slot = 'small' and key_cipher = 'x'")


