import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.main import app
from app.system1 import client as s1
from app.system1.taxonomy import BRANCHES, CLASSES, choose_cause

QS = {"q": {"type": "choice", "instructions": "Pick one", "criteria": {"A": "first", "B": "second"}}}


@pytest.fixture
def tenant():
    with connect() as conn:
        tid = conn.execute("select id from tenant where name = 'Demo A'").fetchone()["id"]
        conn.execute("update tenant set system1_enabled = true where id = %s", (tid,))
        conn.execute("delete from decision_call where tenant_id = %s", (tid,))
    yield tid
    with connect() as conn:
        conn.execute("update tenant set system1_enabled = true where id = %s", (tid,))


def mock(handler):
    sent = []

    def wrapped(request):
        sent.append(request)
        return handler(request, len(sent))
    return httpx.Client(transport=httpx.MockTransport(wrapped)), sent


def ok(request, n, p=0.9):
    ids = json.loads(request.content)["questions"]
    return httpx.Response(200, json={"answers": {i: {"type": "choice", "probabilities": {"A": p, "B": 1 - p}} for i in ids}})


def run(tid, http, fallback=None, key="test-key", **kw):
    with connect() as conn:
        return s1.decide(conn, tid, "test", "state text", QS, item_id="x1", http=http, key=key, sleep=lambda s: None, fallback=fallback, **kw)


def calls(tid):
    with connect() as conn:
        return conn.execute("select * from decision_call where tenant_id = %s order by id", (tid,)).fetchall()


def test_request_pins_the_model_sends_the_key_and_logs_the_call(tenant):
    http, sent = mock(ok)
    d = run(tenant, http)
    body = json.loads(sent[0].content)
    assert body["model"] == "typesafe/jev-1.13" and body["questions"] == QS and body["state"] == "state text"
    assert sent[0].headers["authorization"] == "Bearer test-key" and str(sent[0].url) == "https://openrouter.ai/api/v1/decisions"
    assert d.route == "system1" and d.answers["q"].value == "A" and d.answers["q"].p == 0.9
    [row] = calls(tenant)
    assert row["route"] == "system1" and row["model_version"] == "typesafe/jev-1.13" and row["latency_ms"] >= 0
    assert row["cost_usd"] is not None and row["spec"] == "test" and row["item_id"] == "x1" and not row["bug"]
    assert "test-key" not in json.dumps(dict(row), default=str)


def test_several_questions_go_in_one_call(tenant):
    http, sent = mock(ok)
    d = s1.decide  # noqa: F841
    two = {**QS, "r": QS["q"]}
    with connect() as conn:
        out = s1.decide(conn, tenant, "test", "s", two, http=http, key="k", sleep=lambda s: None)
    assert len(sent) == 1 and set(out.answers) == {"q", "r"} and len(calls(tenant)) == 1


@pytest.mark.parametrize("status", [402, 403, 404])
def test_account_and_model_errors_use_the_fallback_and_say_so(tenant, status):
    http, _ = mock(lambda r, n: httpx.Response(status, json={"error": "x"}))
    d = run(tenant, http, fallback=lambda qs: {"q": s1.Answer("choice", "B", 1.0, {"B": 1.0})})
    assert d.route == "fallback" and d.answers["q"].value == "B" and str(status) in d.reason
    assert calls(tenant)[0]["route"] == "fallback" and not calls(tenant)[0]["bug"]


def test_429_is_retried_with_backoff_then_falls_back(tenant):
    waits = []
    http, sent = mock(lambda r, n: httpx.Response(429, headers={"retry-after": "2"}))
    with connect() as conn:
        d = s1.decide(conn, tenant, "t", "s", QS, http=http, key="k", sleep=waits.append)
    assert len(sent) == 4 and d.route == "fallback" and waits == [2, 2, 2]


def test_429_then_success_is_a_normal_system1_call(tenant):
    http, sent = mock(lambda r, n: httpx.Response(429) if n == 1 else ok(r, n))
    assert run(tenant, http).route == "system1" and len(sent) == 2


def test_400_is_logged_as_a_bug_and_does_not_fall_back(tenant):
    http, sent = mock(lambda r, n: httpx.Response(400, json={"error": "bad"}))
    d = run(tenant, http, fallback=lambda qs: pytest.fail("fallback must not run"))
    assert d.route == "error" and d.answers == {} and len(sent) == 1
    assert calls(tenant)[0]["bug"] is True


def test_invalid_shape_and_network_failure_fall_back(tenant):
    assert run(tenant, mock(lambda r, n: httpx.Response(200, json={"nope": 1}))[0]).route == "fallback"

    def boom(r, n):
        raise httpx.ConnectError("down")
    assert run(tenant, mock(boom)[0]).route == "fallback"


def test_502_is_retried_then_falls_back(tenant):
    http, sent = mock(lambda r, n: httpx.Response(502))
    assert run(tenant, http).route == "fallback" and len(sent) == 4


def test_a_refusal_goes_to_the_human_queue(tenant):
    http, _ = mock(lambda r, n: httpx.Response(200, json={"answers": {"q": {"type": "refusal"}}}))
    d = run(tenant, http)
    assert d.route == "human" and d.answers["q"].refused


def test_missing_key_and_tenant_switch_never_reach_the_network(tenant):
    http, sent = mock(ok)
    assert run(tenant, http, key="").route == "fallback"
    with connect() as conn:
        conn.execute("update tenant set system1_enabled = false where id = %s", (tenant,))
    d = run(tenant, http)
    assert d.route == "off" and not sent and "turned off" in d.reason


def test_default_fallback_abstains_so_the_item_goes_to_a_person(tenant):
    d = run(tenant, mock(lambda r, n: httpx.Response(402))[0])
    assert d.answers["q"].value == "UNKNOWN" and d.answers["q"].p == 0.0


# --- the 28-class cause question ---

def test_every_cause_has_a_description_and_one_branch():
    assert len(CLASSES) == 28 and all(CLASSES.values())
    assert sorted(c for cs in BRANCHES.values() for c in cs) == sorted(CLASSES)


def cause_handler(winner):
    def h(request, n):
        qs = json.loads(request.content)["questions"]
        crit = list(qs["cause"]["criteria"])
        pick = winner if winner in crit else crit[0]
        return httpx.Response(200, json={"answers": {"cause": {"type": "choice", "probabilities": {k: (0.8 if k == pick else 0.2 / (len(crit) - 1)) for k in crit}}}})
    return h


def test_single_stage_asks_all_28_plus_unknown_in_one_call(tenant):
    http, sent = mock(cause_handler("INV_VALUE_DIFF"))
    with connect() as conn:
        d = choose_cause(conn, tenant, "exception text", http=http, key="k", two_stage=False, sleep=lambda s: None)
    assert len(sent) == 1 and len(json.loads(sent[0].content)["questions"]["cause"]["criteria"]) == 29
    assert d.cause == "INV_VALUE_DIFF" and d.p == pytest.approx(0.8)


def test_two_stage_asks_the_branch_then_the_class_and_multiplies_probabilities(tenant):
    def h(request, n):
        qs = json.loads(request.content)["questions"]
        crit = list(qs["cause"]["criteria"])
        pick = "INV" if n == 1 else "INV_VALUE_DIFF"
        return httpx.Response(200, json={"answers": {"cause": {"type": "choice", "probabilities": {k: (0.9 if k == pick else 0.1 / (len(crit) - 1)) for k in crit}}}})
    http, sent = mock(h)
    with connect() as conn:
        d = choose_cause(conn, tenant, "exception text", http=http, key="k", two_stage=True, sleep=lambda s: None)
    assert len(sent) == 2 and d.cause == "INV_VALUE_DIFF" and d.p == pytest.approx(0.81)
    assert len(json.loads(sent[1].content)["questions"]["cause"]["criteria"]) == len(BRANCHES["INV"]) + 1


def test_a_branch_that_says_unknown_stops_early(tenant):
    http, sent = mock(cause_handler("UNKNOWN"))
    with connect() as conn:
        d = choose_cause(conn, tenant, "t", http=http, key="k", two_stage=True, sleep=lambda s: None)
    assert d.cause == "UNKNOWN" and len(sent) == 1


# --- the settings and log endpoints ---

@pytest.fixture(scope="module")
def api():
    with TestClient(app) as c:
        yield c


def hdr(api, email):
    token = api.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {token}"}


def test_settings_screen_data_states_where_decision_text_goes(api, tenant):
    r = api.get("/api/system1", headers=hdr(api, "executive@a.test")).json()
    assert r["enabled"] is True and r["model"] == "typesafe/jev-1.13" and "OpenRouter" in r["notice"] and "Jev" in r["notice"]


def test_switch_is_role_checked_tenant_scoped_and_audited(api, tenant):
    ex, ap, b = hdr(api, "executive@a.test"), hdr(api, "approver@a.test"), hdr(api, "approver@b.test")
    assert api.put("/api/system1", json={"enabled": False}, headers=ex).status_code == 403
    assert api.put("/api/system1", json={"enabled": False}, headers=ap).json()["enabled"] is False
    assert api.get("/api/system1", headers=b).json()["enabled"] is True
    ev = api.get("/api/audit", params={"object_type": "system1"}, headers=ap).json()[0]
    assert ev["action"] == "system1.switch" and ev["before"] == {"enabled": True} and ev["after"] == {"enabled": False}


def test_call_log_is_tenant_scoped_and_hides_content(api, tenant):
    run(tenant, mock(ok)[0])
    rows = api.get("/api/decision-calls", headers=hdr(api, "approver@a.test")).json()
    assert rows and {"route", "latency_ms", "cost_usd", "model_version", "spec"} <= set(rows[0])
    assert "state" not in rows[0] and "request_hash" in rows[0]
    assert api.get("/api/decision-calls", headers=hdr(api, "approver@b.test")).json() == []
    assert api.get("/api/decision-calls", headers=hdr(api, "executive@a.test")).status_code == 403
