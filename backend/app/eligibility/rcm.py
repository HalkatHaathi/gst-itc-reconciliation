"""Imports and reverse-charge purchases among the books' unmatched entries. Pure except for the question to the local model.

An import is recognised by its Bill of Entry number in the customs record, and its credit month is the ICEGATE reference date's month.
A reverse-charge purchase is recognised by a ledger on the rule table's lists, or else by the local model on the narration,
which is only ever an Unverified lead.
"""
import re
from dataclasses import dataclass
from decimal import Decimal

MIN_P = 0.6
STEPS = "Pay the tax in cash first, raise the self-invoice and payment voucher, then the credit can be claimed."


def key(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def listed(value, ledger: str) -> bool:
    items = value.get("ledgers") if isinstance(value, dict) else None
    return isinstance(items, list) and key(ledger) in {key(x) for x in items if isinstance(x, str)}


@dataclass
class Row:
    book_id: int
    invoice_no: str
    supplier_gstin: str
    ledger: str
    narration: str
    tax: Decimal


def ask(ledger: str, narration: str) -> dict:
    saying = re.search(r"reverse\s*charge|\brcm\b", f"{ledger} {narration}", re.I) is not None
    return {"value": "RCM" if saying else "UNKNOWN", "p": .85 if saying else .5, "route": "local"}


def identify(rows: list[Row], imports: dict, notified, s9_4, ask_model) -> dict:
    """imports: key(boe_no) -> record. notified and s9_4 are Rule objects. Returns book_id -> result for every row recognised."""
    out = {}
    for r in rows:
        if key(r.invoice_no) in imports:
            out[r.book_id] = dict(kind="import", source="customs record", p=None, rule_key=None, state="Verified", reason="Bill of Entry number is in the customs record")
            continue
        hit = next(((rule, k) for rule, k in ((notified, "rcm_notified_services"), (s9_4, "rcm_section_9_4")) if rule.usable and listed(rule.value, r.ledger)), None)
        if hit:
            out[r.book_id] = dict(kind="rcm", source="rule table", p=None, rule_key=hit[1], state=hit[0].state, reason=f"Ledger is on the {hit[1]} list")
            continue
        a = ask_model(r)
        if a["value"] == "RCM" and a["p"] >= MIN_P:
            out[r.book_id] = dict(kind="rcm", source="local model", p=a["p"], rule_key=None, state="Unverified lead",
                                  reason="The narration reads as reverse charge; a person must confirm")
    return out
