import psycopg
import pytest
from fastapi.testclient import TestClient

from app.db import DATABASE_URL, DEV_PASSWORD
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def login(client, email, password=DEV_PASSWORD):
    r = client.post("/api/login", json={"email": email, "password": password})
    return r


def auth(client, email):
    token = login(client, email).json()["token"]
    return {"authorization": f"Bearer {token}"}


ROLES = ["executive", "approver", "ca"]


@pytest.mark.parametrize("role", ROLES)
def test_each_role_can_sign_in(client, role):
    r = login(client, f"{role}@a.test")
    assert r.status_code == 200 and r.json()["role"] == role


def test_wrong_password_and_unknown_user_are_rejected_alike(client):
    a = login(client, "approver@a.test", "nope")
    b = login(client, "ghost@a.test")
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_every_data_endpoint_requires_a_token(client):
    open_paths = {"/health", "/api/login", "/api/signup", "/api/reply/{token}",  # a supplier answers through a private link, no sign-in
                  "/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}
    paths = app.openapi()["paths"]
    assert len(paths) > 50  # an empty list would pass the loop below without checking anything
    for route, operations in paths.items():
        if route in open_paths:
            continue
        for method in (m.upper() for m in operations):
            assert client.request(method, route.replace("{month_id}", "1")).status_code == 401, (method, route)


def test_wrong_role_is_forbidden(client):
    ex = auth(client, "executive@a.test")
    assert client.get("/api/months", headers=ex).status_code == 200
    assert client.post("/api/months/1/status", json={"status": "approved"}, headers=ex).status_code == 403
    assert client.get("/api/audit", headers=ex).status_code == 403


def test_tenants_are_isolated(client):
    a = auth(client, "approver@a.test")
    b = auth(client, "approver@b.test")
    a_months = client.get("/api/months", headers=a).json()
    b_months = client.get("/api/months", headers=b).json()
    assert a_months and b_months
    assert {m["id"] for m in a_months}.isdisjoint({m["id"] for m in b_months})
    foreign = a_months[0]["id"]
    assert client.post(f"/api/months/{foreign}/status", json={"status": "approved"}, headers=b).status_code == 404
    b_events = client.get("/api/audit", headers=b).json()
    assert b_events and all(e["actor_email"].endswith("@b.test") for e in b_events)


def test_state_change_is_audited_with_before_and_after(client):
    h = auth(client, "approver@a.test")
    month = client.get("/api/months", headers=h).json()[0]
    new = "approved" if month["status"] != "approved" else "in_review"
    if new == "approved":  # the seeded month has open exceptions, so a plain approve is refused
        r = client.post(f"/api/months/{month['id']}/status", json={"status": new}, headers=h)
        assert r.status_code == 409 and "only in books" in r.json()["detail"]
    assert client.post(f"/api/months/{month['id']}/status", json={"status": new, "confirm_open": True}, headers=h).status_code == 200
    events = client.get("/api/audit", params={"object_type": "month", "object_id": month["id"]}, headers=h).json()
    e = events[0]
    assert (e["actor_email"], e["role"], e["action"]) == ("approver@a.test", "approver", "month.status")
    assert e["before"]["status"] == month["status"] and e["after"]["status"] == new and e["at"]


def test_invalid_status_is_rejected_without_an_event(client):
    h = auth(client, "approver@a.test")
    month = client.get("/api/months", headers=h).json()[0]
    n = len(client.get("/api/audit", params={"object_type": "month"}, headers=h).json())
    assert client.post(f"/api/months/{month['id']}/status", json={"status": "bogus"}, headers=h).status_code == 422
    assert len(client.get("/api/audit", params={"object_type": "month"}, headers=h).json()) == n


def test_audit_can_be_filtered_by_actor_and_date(client):
    h = auth(client, "ca@a.test")  # signing in writes a login event
    by_actor = client.get("/api/audit", params={"actor": "ca@a.test"}, headers=h).json()
    assert by_actor and all(e["actor_email"] == "ca@a.test" for e in by_actor)
    assert client.get("/api/audit", params={"since": "2999-01-01T00:00:00Z"}, headers=h).json() == []
    assert client.get("/api/audit", params={"until": "2000-01-01T00:00:00Z"}, headers=h).json() == []


def test_audit_log_is_append_only_even_for_the_app_connection():
    with psycopg.connect(DATABASE_URL) as conn:
        for sql in ("update audit_event set action = 'x'", "delete from audit_event", "truncate audit_event"):
            with pytest.raises(psycopg.errors.RaiseException):
                conn.execute(sql)
            conn.rollback()


def test_ten_wrong_passwords_lock_that_email_for_a_while_but_not_others(client):
    for _ in range(10):
        assert login(client, "approver@b.test", "wrong-password").status_code == 401
    assert login(client, "Approver@B.test").status_code == 429  # even the right password waits; case does not get around it
    assert login(client, "executive@b.test").status_code == 200
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute("delete from login_failure where email = 'approver@b.test'")
    assert login(client, "approver@b.test").status_code == 200
