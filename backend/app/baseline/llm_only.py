"""LLM-only rung: the tenant's strong model names the cause with no System 1, no rules and no router, on the same evidence System 1 sees."""
import json
import re

from psycopg.types.json import Jsonb

from ..explain import evidence
from ..explain.second import OPTIONS
from ..slots import guard, llm
from ..world.scorer import shifted_cases
from . import calibration
from .metrics import report

LABEL = "Synthetic data only. The tenant's own strong model scored on generated and hand-written cases, not real filings."


def _prompt(rec) -> str:
    ev = evidence.supplied(rec, None, [])
    return ("Name the single cause that best explains why this GST invoice exception does not reconcile, or UNKNOWN if the evidence does not support one.\n\n"
            "Causes:\n" + "\n".join(f"- {k}: {v}" for k, v in OPTIONS.items()) + "\n\nEvidence:\n" + "\n".join(f"{k}: {v}" for k, v in ev.items()) +
            '\n\nReply with only JSON: {"cause": "<cause>"}')


def _score(conn, tenant_id: int, cases: list) -> tuple[dict, str | None]:
    actual, pred, unusable, tin, tout, ms, version = [], [], 0, 0, 0, 0, None
    for rec, label in cases:
        actual.append(label)
        try:
            out = llm.complete(conn, tenant_id, "strong", [{"role": "user", "content": _prompt(rec)}], purpose="llm_only", max_tokens=100)
        except (RuntimeError, guard.Refused):
            pred.append("UNKNOWN")
            unusable += 1
            continue
        version = out["model_version"]
        tin, tout = tin + (out["tokens_in"] or 0), tout + (out["tokens_out"] or 0)
        m = re.search(r"\{.*\}", out["text"], re.S)
        try:
            cause = json.loads(m.group(0)).get("cause") if m else None
        except ValueError:
            cause = None
        if cause in OPTIONS:
            pred.append(cause)
        else:
            pred.append("UNKNOWN")
            unusable += 1
    n = len(cases)
    row = conn.execute("select coalesce(avg(latency_ms), 0)::float as ms from (select latency_ms from slot_call where tenant_id = %s and purpose = 'llm_only' order by id desc limit %s) t", (tenant_id, n)).fetchone()
    return {**report(actual, pred), "unusable": unusable, "tokens_in": tin, "tokens_out": tout, "latency_ms_per_1000": row["ms"] * 1000,
            "cost_usd_per_1000": None, "cost_note": "priced by your own provider; tokens are reported instead"}, version


def run(conn, tenant_id: int, limit: int = 100, n: int = 400, months: int = 6) -> dict:
    held = calibration.heldout_data(n, months)
    stride = max(1, len(held) // limit)
    sample = held[::stride][:limit]
    heldout, v1 = _score(conn, tenant_id, sample)
    shifted, v2 = _score(conn, tenant_id, shifted_cases())
    result = {"synthetic": True, "label": LABEL, "model_version": v2 or v1, "heldout": heldout, "shifted": shifted,
              "note": f"Held-out is a deterministic sample of {len(sample)} of {len(held)} exceptions; the shifted set is all 56 cases."}
    conn.execute("insert into llm_baseline (tenant_id, model_version, result) values (%s, %s, %s)", (tenant_id, result["model_version"] or "unknown", Jsonb(result)))
    return result
