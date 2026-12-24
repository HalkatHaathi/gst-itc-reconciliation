"""Policy against law. Precedence is law, then company policy, then defaults.

A policy answer that contradicts a usable rule (Verified, or a standard rule) is Conflicting and is shown, never silently overridden or silently kept.
If the rule is neither, there is nothing to check against, and the answer is "Could not check", not "fine".
"""
from datetime import date

from ..rules.table import lookup


def _fiscal(month: int, day: int) -> tuple:
    return ((month - 4) % 12, day)


def _day(law):
    return law.get("day") if isinstance(law, dict) and isinstance(law.get("day"), int) else None


def _conflict_pending(p, law):
    may = law.get("may_stay_pending") if isinstance(law, dict) else None
    if not isinstance(may, bool):
        return None, False
    return ("The law value says credit notes may not be kept pending" if p and not may else None), True


def _conflict_cutoff(p, law):
    d = _day(law)
    return (None if d is None else (f"The cut-off day in the rule table is {d}, not {p}" if p != d else None)), d is not None


def _conflict_deadline(p, law):
    ok = isinstance(law, dict) and isinstance(law.get("month"), int) and isinstance(law.get("day"), int)
    if not ok:
        return None, False
    return ("Your last claim date is later than the one in the rule table" if _fiscal(p["month"], p["day"]) > _fiscal(law["month"], law["day"]) else None), True


def _conflict_threshold(p, law):
    r = law.get("rupees") if isinstance(law, dict) else None
    if not isinstance(r, (int, float)) or isinstance(r, bool):
        return None, False
    return ("Your threshold is higher than the one in the rule table, so it would flag less than the law requires" if p > r else None), True


def _conflict_blocked(p, law):
    cats = law.get("categories") if isinstance(law, dict) else None
    if not isinstance(cats, list):
        return None, False
    bad = sorted({c for c in p if c.strip().lower() in {x.lower() for x in cats if isinstance(x, str)}})
    return (f"These categories are on the blocked list: {', '.join(bad)}" if bad else None), True


# policy key: (rule key, comparison returning (reason or None, whether the law value could be read), scalar the law gives for precedence)
LAW = {
    "ims_credit_notes_may_stay_pending": ("ims_credit_note_pending", _conflict_pending, None),
    "ims_cutoff_day": ("ims_cutoff_day", _conflict_cutoff, _day),
    "claim_deadline": ("section_16_4_deadline", _conflict_deadline, None),
    "claim_threshold_rupees": ("claim_comparison_threshold", _conflict_threshold, None),
    "always_claim_categories": ("blocked_credit_list_17_5", _conflict_blocked, None),
}


def current(conn, tenant_id: int) -> tuple[int, dict]:
    row = conn.execute("select version, entries from policy_version where tenant_id = %s order by version desc limit 1", (tenant_id,)).fetchone()
    return (row["version"], row["entries"]) if row else (0, {})


def checks(conn, tenant_id: int, entries: dict, as_of: date) -> list[dict]:
    out = []
    for key, value in entries.items():
        if key not in LAW:
            continue
        rule_key, compare, _ = LAW[key]
        rule = lookup(conn, rule_key, as_of, tenant_id)
        base = {"key": key, "rule_key": rule_key, "policy_value": value, "law_value": rule.value if rule.usable else None}
        if not rule.usable:
            out.append({**base, "state": "Could not check", "reason": f"The law value ({rule_key}) is {rule.state}, so this answer cannot be checked against it yet"})
            continue
        reason, readable = compare(value, rule.value)
        if not readable:
            out.append({**base, "state": "Could not check", "reason": f"The value of {rule_key} is not in a shape this check can read"})
        elif reason:
            out.append({**base, "state": "Conflicting", "reason": reason})
    return out


def own_last_day(entries: dict, law: dict) -> dict:
    """The day to plan for: the company's own last claim date when it is the earlier one. The law's date still decides what is lost."""
    own = entries.get("claim_deadline")
    return own if own and _fiscal(own["month"], own["day"]) < _fiscal(law["month"], law["day"]) else law


def effective(conn, tenant_id: int, key: str, default, as_of: date) -> dict:
    """The value the system should act on, and where it came from."""
    if key in LAW and LAW[key][2]:
        rule = lookup(conn, LAW[key][0], as_of, tenant_id)
        law = LAW[key][2](rule.value) if rule.usable else None
        if law is not None:
            return {"value": law, "source": "law"}
    _, entries = current(conn, tenant_id)
    if key in entries:
        return {"value": entries[key], "source": "policy"}
    return {"value": default, "source": "default"}
