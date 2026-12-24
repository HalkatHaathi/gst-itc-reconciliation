"""Second opinion and plain-words narration by the tenant's own models.

Both must cite only the evidence ids that were supplied and, in the text they write, use only numbers that appear in that
evidence. Breaking either rule is a hard failure: the answer is dropped and the item goes to a person.
"""
import json
import re
from decimal import Decimal, InvalidOperation

from ..slots import guard, llm
from ..taxonomy import CLASSES, UNKNOWN
from . import evidence

OPTIONS = {**CLASSES, "UNKNOWN": UNKNOWN}
_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _dec(token: str):
    try:
        return Decimal(token.replace(",", "").rstrip("."))
    except InvalidOperation:
        return None


def numbers_supported(text: str, ev: dict, extra: str = "") -> bool:
    """True when every number of two or more digits in `text` equals a number in the evidence (formatting aside)."""
    known = {d for t in _NUM.findall(" ".join([*ev, *ev.values(), extra])) if (d := _dec(t)) is not None}
    return all((d := _dec(t)) is None or d in known or len(re.sub(r"\D", "", t)) < 2 for t in _NUM.findall(text.replace("₹", " ")))


def _ask(conn, tenant_id: int, slots: tuple, prompt: str, purpose: str):
    """Runs the first enabled slot of `slots`. Returns (result, None), or (None, ('unavailable' | 'error', why))."""
    for slot in slots:
        try:
            return llm.complete(conn, tenant_id, slot, [{"role": "user", "content": prompt}], purpose=purpose, max_tokens=400), None
        except llm.SlotUnavailable:
            continue
        except (RuntimeError, guard.Refused) as e:
            return None, ("error", f"The {slot} model call failed: {e}")
    return None, ("unavailable", "No strong model is enabled for this tenant")


def _json(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text, re.S)
    try:
        out = json.loads(m.group(0)) if m else None
    except ValueError:
        return None
    return out if isinstance(out, dict) else None


def opinion(conn, tenant_id: int, ev: dict, first_cause: str, first_p: float) -> dict:
    prompt = (
        "SECOND OPINION. A fast model proposed a cause for this GST invoice exception. Decide which single cause fits the evidence best, "
        "or UNKNOWN if the evidence does not support any. Use only the evidence below; cite the ids you rely on.\n\n"
        "Causes:\n" + "\n".join(f"- {k}: {v}" for k, v in OPTIONS.items()) +
        "\n\nEvidence:\n" + "\n".join(f"{k}: {v}" for k, v in ev.items()) + "\n\nEvidence ids: " + ", ".join(ev) +
        f"\nFirst-pass cause: {first_cause} (probability {first_p:.2f})\n\n"
        'Reply with only JSON: {"cause": "<cause>", "cited": ["<evidence id>", ...], "reason": "<one or two plain sentences>"}')
    res, fail = _ask(conn, tenant_id, ("strong",), prompt, "second_opinion")
    if fail:
        return {"status": fail[0], "why": fail[1]}
    base = {"slot": res["slot"], "model_version": res["model_version"]}
    got = _json(res["text"])
    if not got:
        return {**base, "status": "rejected", "why": "The answer was not usable JSON"}
    cause, cited, reason = got.get("cause"), got.get("cited"), got.get("reason")
    if cause not in OPTIONS:
        return {**base, "status": "rejected", "why": f"The answer named a cause that is not in the taxonomy ({cause})"}
    if not isinstance(cited, list) or not cited or not all(isinstance(c, str) for c in cited):
        return {**base, "status": "rejected", "why": "The answer cited no evidence"}
    bad = evidence.outside(cited, ev)
    if bad:
        return {**base, "status": "rejected", "invented": True, "why": f"Invented citation, evidence the system never supplied: {', '.join(bad)}"}
    if not isinstance(reason, str) or not numbers_supported(reason, ev):
        return {**base, "status": "rejected", "invented": True, "why": "The reason used a number that is not in the supplied evidence"}
    return {**base, "status": "ok", "cause": cause, "cited": cited, "reason": reason}


def narrate(conn, tenant_id: int, cause: str, ev: dict, action: str) -> dict | None:
    """Plain-words reason and next step. None when no model is enabled; a dict with status 'rejected' when the answer broke a rule."""
    prompt = (
        "NARRATION. Explain in plain words, for an accounts clerk, why this invoice does not reconcile and what to do next. "
        "Use only the evidence below and cite the ids you rely on. Do not state any law, rate, deadline or amount that is not in the evidence. "
        f"The proposed cause is {cause}: {OPTIONS[cause]}\nThe standard next step is: {action}\n\n"
        "Evidence:\n" + "\n".join(f"{k}: {v}" for k, v in ev.items()) + "\n\nEvidence ids: " + ", ".join(ev) + "\n\n"
        'Reply with only JSON: {"reason": "<one or two sentences>", "next_action": "<one sentence>", "cited": ["<evidence id>", ...]}')
    res, fail = _ask(conn, tenant_id, ("small", "strong"), prompt, "narration")
    if fail:
        return None if fail[0] == "unavailable" else {"status": "rejected", "why": fail[1]}
    base = {"slot": res["slot"], "model_version": res["model_version"]}
    got = _json(res["text"]) or {}
    reason, nxt, cited = got.get("reason"), got.get("next_action"), got.get("cited")
    if not (isinstance(reason, str) and isinstance(nxt, str) and isinstance(cited, list) and cited and all(isinstance(c, str) for c in cited)):
        return {**base, "status": "rejected", "why": "The answer was missing a reason, a next step or citations"}
    bad = evidence.outside(cited, ev)
    if bad:
        return {**base, "status": "rejected", "why": f"Invented citation: {', '.join(bad)}"}
    if not (numbers_supported(reason, ev) and numbers_supported(nxt, ev, action)):
        return {**base, "status": "rejected", "why": "The text used a number that is not in the supplied evidence"}
    return {**base, "status": "ok", "reason": reason, "next_action": nxt, "cited": cited}
