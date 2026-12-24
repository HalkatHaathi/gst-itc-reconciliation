"""Typed-decision client for Jev (System 1) through OpenRouter's Decisions endpoint.

Contract is from the OpenRouter pages for typesafe/jev-1.13. The exact response field names are an assumption
(`probabilities` per option for choice and score, `probability` for noul, `{"type": "refusal"}` for a refusal);
anything that does not parse is treated as an invalid shape and falls back. Run `python -m app.system1.probe` once
with a real key to check the assumption.
"""
import hashlib
import json
import os
import time
from dataclasses import dataclass, field

import httpx
from psycopg.types.json import Jsonb

MODEL = "typesafe/jev-1.13"
URL = "https://openrouter.ai/api/v1/decisions"
USD_PER_INPUT_TOKEN = 0.042 / 1_000_000  # page price; output is free
RETRIES = 3
NOTICE = "Decision text is sent to Jev (model typesafe/jev-1.13) through OpenRouter, using the deployer's OpenRouter account. Turn this off to keep it out; rules and your own models are used instead."


@dataclass
class Answer:
    kind: str
    value: str | None
    p: float
    probs: dict = field(default_factory=dict)
    refused: bool = False


@dataclass
class Decision:
    route: str  # system1 | fallback | human | error | off
    answers: dict
    reason: str = ""


class Invalid(Exception):
    pass


def parse(raw: dict, questions: dict) -> dict:
    answers = (raw or {}).get("answers")
    if not isinstance(answers, dict) or set(answers) != set(questions):
        raise Invalid("answers do not match the questions")
    out = {}
    for qid, a in answers.items():
        if not isinstance(a, dict):
            raise Invalid("answer is not an object")
        if a.get("type") == "refusal":
            out[qid] = Answer(questions[qid]["type"], None, 0.0, refused=True)
        elif questions[qid]["type"] == "noul":
            p = a.get("probability")
            if not isinstance(p, (int, float)) or not 0 <= p <= 1:
                raise Invalid("noul without a probability")
            out[qid] = Answer("noul", "true" if p >= 0.5 else "false", max(p, 1 - p), {"true": p, "false": 1 - p})
        else:
            probs = a.get("probabilities")
            if not isinstance(probs, dict) or not probs or not all(isinstance(v, (int, float)) for v in probs.values()):
                raise Invalid("no probabilities")
            top = max(probs, key=probs.get)
            out[qid] = Answer(questions[qid]["type"], top, float(probs[top]), {k: float(v) for k, v in probs.items()})
    return out


def abstain(questions: dict) -> dict:
    """Used when there is no better local answer: say UNKNOWN so the item goes to a person."""
    return {q: Answer(spec["type"], "UNKNOWN", 0.0) for q, spec in questions.items()}


def _post(http, key, body, sleep):
    """POST with retries on 429 and 502. Returns the last response."""
    for attempt in range(RETRIES + 1):
        r = http.post(URL, json=body, headers={"authorization": f"Bearer {key}"}, timeout=30)
        if r.status_code not in (429, 502) or attempt == RETRIES:
            return r
        wait = r.headers.get("retry-after", "")
        sleep(min(float(wait), 30) if wait.replace(".", "", 1).isdigit() else 2 ** attempt)


def decide(conn, tenant_id: int, spec: str, state, questions: dict, item_id: str | None = None,
           http: httpx.Client | None = None, key: str | None = None, sleep=time.sleep, fallback=None) -> Decision:
    """Ask Jev one or more typed questions about one item, log the call, and fall back visibly when it cannot answer."""
    body = {"model": MODEL, "state": state, "questions": questions}
    digest = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
    kinds = ",".join(sorted({q["type"] for q in questions.values()}))
    key = os.environ.get("OPENROUTER_API_KEY", "") if key is None else key
    started, status, tokens, bug = time.monotonic(), None, None, False

    def finish(route, answers, reason=""):
        first = next(iter(answers.values()), None)
        conn.execute(
            "insert into decision_call (tenant_id, spec, item_id, kinds, model_version, request_hash, answer, p, latency_ms,"
            " tokens_in, cost_usd, route, reason, http_status, bug) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (tenant_id, spec, item_id, kinds, MODEL, digest,
             Jsonb({q: {"value": a.value, "p": a.p, "refused": a.refused} for q, a in answers.items()}), first.p if first else None,
             int((time.monotonic() - started) * 1000), tokens,
             tokens * USD_PER_INPUT_TOKEN if tokens is not None and route in ("system1", "human") else 0,
             route, reason, status, bug))
        return Decision(route, answers, reason)

    def use_fallback(reason):
        return finish("fallback", (fallback or abstain)(questions), reason)

    if not conn.execute("select system1_enabled from tenant where id = %s", (tenant_id,)).fetchone()["system1_enabled"]:
        return finish("off", (fallback or abstain)(questions), "System 1 is turned off for this tenant")
    if not key:
        return use_fallback("No OpenRouter key is configured")
    cap = conn.execute("select daily_system1_usd as c from ops_setting where tenant_id = %s", (tenant_id,)).fetchone()
    if cap and cap["c"] is not None and conn.execute("select coalesce(sum(cost_usd), 0) as s from decision_call where tenant_id = %s and created_at >= date_trunc('day', now())", (tenant_id,)).fetchone()["s"] >= cap["c"]:
        return use_fallback("The daily System 1 cost limit for this company has been reached")
    http = http or httpx.Client()
    try:
        r = _post(http, key, body, sleep)
    except httpx.HTTPError as e:
        return use_fallback(f"Could not reach OpenRouter ({type(e).__name__})")
    status = r.status_code
    if status == 400:
        bug = True
        return finish("error", {}, "Jev rejected the request as malformed (a bug in this adapter)")
    if status != 200:
        return use_fallback(f"OpenRouter answered {status}")
    try:
        raw = r.json()
        answers = parse(raw, questions)
    except (ValueError, Invalid) as e:
        return use_fallback(f"Reply was not in the expected shape ({e})")
    usage = raw.get("usage", {}) if isinstance(raw, dict) else {}
    # Token count: reported if present, otherwise about four characters a token, so cost is an estimate.
    tokens = usage.get("prompt_tokens") if isinstance(usage.get("prompt_tokens"), int) else len(json.dumps(body, default=str)) // 4
    return finish("human" if any(a.refused for a in answers.values()) else "system1", answers)
