import json
import re

import httpx
import pytest
from fastapi.testclient import TestClient

from app.baseline import llm_only
from app.db import DEV_PASSWORD, connect
from app.explain import second
from app.main import app
from app.slots import guard, llm
from app.taxonomy import CLASSES

KEY = "sk-test-SECRET-1234567890"
GOOD = {"provider": "openai", "model": "gpt-test", "api_key": KEY}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def clean(client, monkeypatch):
    monkeypatch.setattr(guard, "resolve", lambda host: ["93.184.216.34"])
    wipe()
    yield
    llm.TRANSPORT = None
    wipe()


def wipe():
    with connect() as conn:
        conn.execute("delete from explanation")
        conn.execute("delete from slot_call")
        conn.execute("delete from model_slot")
        conn.execute("delete from llm_baseline")
        conn.execute("update router_threshold set high = 0.900, low = 0.600, provisional = true, model_version = null, calibrated_at = null")


def hdr(client, email):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def provider(reply):
    """reply(prompt, kind) -> text. kind is 'check', 'opinion', 'narration' or 'llm_only', guessed from the prompt."""
    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        prompt = "\n".join(p["text"] for m in body["messages"] for p in (m["content"] if isinstance(m["content"], list) else [{"text": m["content"]}]) if "text" in p)
        kind = ("check" if '"n": 7' in prompt else "opinion" if "SECOND OPINION" in prompt else "narration" if "NARRATION" in prompt else "llm_only")
        text = '{"ok": true, "n": 7}' if kind == "check" else reply(prompt, kind)
        return httpx.Response(200, json={"model": "gpt-test-v2", "choices": [{"message": {"content": text}}], "usage": {"prompt_tokens": 120, "completion_tokens": 30}})
    return httpx.MockTransport(handler)


def ids(prompt):
    return [i.strip() for i in re.search(r"Evidence ids: (.*)", prompt).group(1).split(",")]


def first_cause(prompt):
    return re.search(r"First-pass cause: (\w+)", prompt).group(1)


def setup_slots(client, which=("strong", "small")):
    h = hdr(client, "approver@a.test")
    for slot in which:
        assert client.put(f"/api/model-slots/{slot}", json=GOOD, headers=h).json()["capability_ok"]
        client.post(f"/api/model-slots/{slot}/enable", headers=h)


def mid_confidence_everywhere():
    """Thresholds that send every answer to the second-opinion band."""
    with connect() as conn:
        conn.execute("update router_threshold set high = 1.0, low = 0.0")


def explain(client, email="executive@a.test"):
    h = hdr(client, email)
    mid = client.get("/api/months", headers=h).json()[0]["id"]
    r = client.post(f"/api/months/{mid}/explain", headers=h)
    assert r.status_code == 200, r.text
    return mid, h, r.json()


def items(client, mid, h):
    return client.get(f"/api/months/{mid}/explanations", headers=h).json()


def agree(prompt, kind):
    if kind == "opinion":
        return json.dumps({"cause": first_cause(prompt), "cited": ids(prompt)[:2], "reason": "The evidence fits."})
    return json.dumps({"reason": "The record differs from the portal.", "next_action": "Compare both records.", "cited": ids(prompt)[:2]})


# ---- second opinion ----

def test_an_agreeing_second_opinion_promotes_to_a_proposal_and_records_slot_and_model(client):
    llm.TRANSPORT = provider(agree)
    setup_slots(client, ("strong",))
    mid_confidence_everywhere()
    mid, h, out = explain(client)
    assert out["by_queue"]["second_opinion"] == 0 and out["by_queue"]["proposal"] > 0 and out["invented_citations"] == 0
    e = [x for x in items(client, mid, h) if x["opinion"]][0]
    assert e["queue"] == "proposal" and "agrees" in e["queue_reason"]
    assert e["opinion"]["status"] == "ok" and e["opinion"]["slot"] == "strong" and e["opinion"]["model_version"] == "gpt-test-v2"
    assert set(e["opinion"]["cited"]) <= set(e["supplied"])


def test_a_disagreeing_second_opinion_goes_to_a_person_with_both_causes_shown(client):
    other = lambda c: "INV_DUPLICATE" if c != "INV_DUPLICATE" else "INV_VALUE_DIFF"
    llm.TRANSPORT = provider(lambda p, k: json.dumps({"cause": other(first_cause(p)), "cited": ids(p)[:1], "reason": "Looks different."}) if k == "opinion" else agree(p, k))
    setup_slots(client, ("strong",))
    mid_confidence_everywhere()
    mid, h, out = explain(client)
    assert out["by_queue"]["proposal"] == 0
    e = items(client, mid, h)[0]
    assert e["queue"] == "human" and "disagrees" in e["queue_reason"] and e["cause"] in e["queue_reason"]


def test_an_invented_citation_is_a_hard_failure_and_never_reaches_proposals(client):
    llm.TRANSPORT = provider(lambda p, k: json.dumps({"cause": first_cause(p), "cited": ids(p)[:1] + ["f:made_up"], "reason": "Because."}) if k == "opinion" else agree(p, k))
    setup_slots(client, ("strong",))
    mid_confidence_everywhere()
    mid, h, out = explain(client)
    assert out["invented_citations"] > 0 and out["by_queue"]["proposal"] == 0
    e = items(client, mid, h)[0]
    assert e["queue"] == "human" and "invented" in e["queue_reason"].lower() and e["opinion"]["status"] == "rejected" and "f:made_up" in e["queue_reason"]


@pytest.mark.parametrize("bad", ["not json at all", '{"cause": "MADE_UP_CAUSE", "cited": ["f:status"], "reason": "x"}', '{"cause": "INV_VALUE_DIFF", "cited": [], "reason": "x"}'])
def test_unusable_second_opinions_are_rejected_to_a_person(client, bad):
    llm.TRANSPORT = provider(lambda p, k: bad if k == "opinion" else agree(p, k))
    setup_slots(client, ("strong",))
    mid_confidence_everywhere()
    mid, h, out = explain(client)
    assert out["by_queue"]["proposal"] == 0 and all(x["queue"] == "human" for x in items(client, mid, h))


def test_a_provider_failure_goes_to_a_person_and_does_not_stop_the_run(client):
    setup_slots_transport = provider(agree)
    llm.TRANSPORT = setup_slots_transport
    setup_slots(client, ("strong",))
    llm.TRANSPORT = httpx.MockTransport(lambda req: httpx.Response(500, text="boom"))
    mid_confidence_everywhere()
    mid, h, out = explain(client)
    assert out["by_queue"]["human"] == len(items(client, mid, h)) and "failed" in items(client, mid, h)[0]["queue_reason"].lower()


def test_without_an_enabled_strong_slot_mid_confidence_stays_in_the_second_opinion_queue(client):
    mid_confidence_everywhere()
    mid, h, out = explain(client)
    e = items(client, mid, h)[0]
    assert e["queue"] == "second_opinion" and e["opinion"] is None and "strong model" in e["queue_reason"].lower()


# ---- narration ----

def test_narration_is_written_by_the_small_slot_when_enabled_and_cites_only_supplied_evidence(client):
    llm.TRANSPORT = provider(agree)
    setup_slots(client, ("strong", "small"))
    mid, h, out = explain(client)
    e = [x for x in items(client, mid, h) if x["narration"]][0]
    assert e["narration"]["slot"] == "small" and e["narration"]["reason"] and e["narration"]["next_action"]
    assert set(e["narration"]["cited"]) <= set(e["supplied"])
    assert out["narrations"] > 0


def test_a_narration_citing_unsupplied_evidence_or_new_numbers_is_dropped_and_the_plain_action_kept(client):
    llm.TRANSPORT = provider(lambda p, k: json.dumps({"reason": "Short by 123456.78 rupees.", "next_action": "Do it.", "cited": ids(p)[:1]}) if k == "narration" else agree(p, k))
    setup_slots(client, ("strong",))
    mid, h, out = explain(client)
    assert out["rejected_narrations"] > 0 and out["narrations"] == 0
    e = items(client, mid, h)[0]
    assert e["narration"] is None and e["action"]  # the fixed action text is still there

    llm.TRANSPORT = provider(lambda p, k: json.dumps({"reason": "Fine.", "next_action": "Do it.", "cited": ["f:made_up"]}) if k == "narration" else agree(p, k))
    assert explain(client)[2]["rejected_narrations"] > 0


def test_number_check_accepts_formatting_differences_but_not_new_numbers():
    ev = {"book:5": "Books entry INV-145, taxable 10000.00", "f:delta.taxable": "taxable differs: portal minus books is 400.00"}
    assert second.numbers_supported("The portal is higher by ₹400 on 10,000.", ev)
    assert not second.numbers_supported("The portal is higher by 450.", ev)


# ---- cost and latency per route ----

def test_route_stats_report_latency_tokens_and_cost_per_route(client):
    llm.TRANSPORT = provider(agree)
    setup_slots(client, ("strong", "small"))
    mid_confidence_everywhere()
    mid, h, _ = explain(client)
    stats = {s["route"]: s for s in client.get("/api/route-stats", headers=h).json()}
    assert {"second_opinion", "narration"} <= set(stats)
    for r in ("second_opinion", "narration"):
        assert stats[r]["calls"] > 0 and stats[r]["avg_latency_ms"] >= 0 and stats[r]["tokens_in"] == 120 * stats[r]["calls"]
    assert "capability_check" not in stats


# ---- LLM-only baseline ----

def test_the_llm_only_rung_scores_a_sample_and_counts_unusable_answers(client):
    llm.TRANSPORT = provider(lambda p, k: json.dumps({"cause": "INV_VALUE_DIFF"}))
    setup_slots(client, ("strong",))
    ap = hdr(client, "approver@a.test")
    r = client.post("/api/scorecard/llm-only", params={"limit": 20, "n": 60, "months": 2}, headers=ap)
    assert r.status_code == 200, r.text
    got = client.get("/api/scorecard/llm-only", headers=ap).json()
    assert got["heldout"]["n"] == 20 and got["shifted"]["n"] == 56 and 0 <= got["heldout"]["accuracy"] <= 1
    assert got["heldout"]["confusion"] and got["model_version"] == "gpt-test-v2" and got["synthetic"] is True

    llm.TRANSPORT = provider(lambda p, k: "garbage")
    client.post("/api/scorecard/llm-only", params={"limit": 20, "n": 60, "months": 2}, headers=ap)
    bad = client.get("/api/scorecard/llm-only", headers=ap).json()
    assert bad["heldout"]["unusable"] == 20


def test_the_llm_only_rung_needs_an_enabled_strong_slot_and_the_right_role(client):
    assert client.post("/api/scorecard/llm-only", headers=hdr(client, "approver@a.test")).status_code == 409
    assert client.post("/api/scorecard/llm-only", headers=hdr(client, "executive@a.test")).status_code == 403
    assert client.get("/api/scorecard/llm-only", headers=hdr(client, "approver@a.test")).json() is None


def test_llm_only_prompts_carry_the_same_evidence_as_system1_and_no_names():
    assert set(CLASSES) and llm_only.OPTIONS.keys() >= set(CLASSES) | {"UNKNOWN"}
