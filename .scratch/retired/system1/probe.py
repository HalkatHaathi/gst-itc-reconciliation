"""One-off live check of the 28-option question against the real Jev endpoint. Needs OPENROUTER_API_KEY.

    docker-compose run --rm backend python -m app.system1.probe

It sends one invented, non-sensitive example. It prints whether the single 28-option form returned a usable answer
and whether the two-stage form did, and what the response looked like (field names only, no key).
"""
import json
import os

import httpx

from . import client
from .taxonomy import CLASSES, INSTRUCTIONS, UNKNOWN

STATE = "Books: invoice INV-145, supplier GSTIN 27AAPFU0939F1ZV, taxable 10000.00. Portal: same invoice, taxable 10400.00."


def main():
    if not os.environ.get("OPENROUTER_API_KEY"):
        raise SystemExit("Set OPENROUTER_API_KEY first.")
    q = {"cause": {"type": "choice", "instructions": INSTRUCTIONS, "criteria": {**CLASSES, "UNKNOWN": UNKNOWN}}}
    r = httpx.post(client.URL, json={"model": client.MODEL, "state": STATE, "questions": q},
                   headers={"authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"}, timeout=60)
    print("status", r.status_code)
    try:
        raw = r.json()
    except ValueError:
        raise SystemExit(f"Not JSON: {r.text[:200]}")
    print("top-level keys:", sorted(raw))
    a = raw.get("answers", {}).get("cause", {})
    print("answer keys:", sorted(a))
    try:
        parsed = client.parse(raw, q)["cause"]
        print(f"parsed ok: {parsed.value} p={parsed.p:.3f} options_scored={len(parsed.probs)} (expected 29; expected answer INV_VALUE_DIFF)")
    except client.Invalid as e:
        print("PARSE FAILED:", e, "\nraw:", json.dumps(raw)[:600])


if __name__ == "__main__":
    main()
