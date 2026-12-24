"""Recommended accept, reject-or-pending decision for one supplier record in the invoice management screen.

Pure rules over the match result. A recommendation is Verified only when exact matching alone determines it; anything else is a
proposal for a person. Whether a credit note may be kept pending is a rule-table value, so until a CA verifies it the answer is "Needs CA".
This module cannot send anything anywhere: it takes plain values and returns plain values.
"""


def _may_stay_pending(credit_rule) -> bool | None:
    if credit_rule.usable and isinstance(credit_rule.value, dict) and isinstance(credit_rule.value.get("may_stay_pending"), bool):
        return credit_rule.value["may_stay_pending"]
    return None


def recommend(doc_type: str, status: str, itc_available: str, duplicate: bool, has_proposal: bool, deltas: dict, cause: str | None, credit_rule, company_pends: bool = True) -> dict:
    credit_note = doc_type == "credit_note"
    allowed = (_may_stay_pending(credit_rule) if company_pends else False) if credit_note else True  # a company may be stricter than the law, never looser
    cannot_pend = None if allowed is None else (not allowed)
    reasons: list[str] = []
    if duplicate:
        rec, state = "pending", "Unverified lead"
        reasons.append("This is a duplicate: the same supplier and invoice number appear more than once")
    elif status == "reconciled" and itc_available != "Y":
        rec, state = "pending", "Unverified lead"
        reasons.append("Matches the books, but the portal shows the credit as not available")
    elif status == "reconciled":
        rec, state = "accept", "Verified"
        reasons.append("Matches the books record exactly on supplier, invoice number and amounts")
    elif status == "mismatched":
        rec, state = "pending", "Unverified lead"
        reasons += [f"{f} differs: portal minus books is {d}" for f, d in sorted(deltas.items())] or ["The amounts differ from the books"]
    elif status == "mismatch_in_period":
        rec, state = "pending", "Unverified lead"
        reasons.append("The books record this invoice in another month")
    elif has_proposal:
        rec, state = "pending", "Unverified lead"
        reasons.append("A probable match to a books entry was proposed; review that first")
    else:
        rec, state = "pending", "Unverified lead"
        reasons.append("This record is not in the books")
    if cause and rec != "accept":
        reasons.append(f"Proposed cause: {cause} (a proposal, not confirmed)")
    if credit_note and rec == "pending":
        if cannot_pend:
            rec, state = None, "Unverified lead"
            reasons.append("This credit note cannot be kept pending, so a person must accept or reject it")
        elif cannot_pend is None and status == "only_on_portal":
            rec, state = None, "Needs CA"
            reasons.append("Needs CA: whether a credit note may be kept pending is not verified, so a person must decide")
    return {"recommendation": rec, "state": state, "reasons": reasons, "credit_note": credit_note, "cannot_pend": cannot_pend}
