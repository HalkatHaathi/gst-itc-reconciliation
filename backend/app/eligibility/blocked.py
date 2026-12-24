"""Applies the blocked-credit rule to a category. Pure: the rule row and the category go in, an outcome and its state come out.

A model never decides this. Whether a category is blocked is the value of the rule table row, and the result carries that row's state.
"""
CONFIRMED = ("tenant mapping", "policy mapping")


def listed(rule) -> list | None:
    """The blocked category keys from a usable rule, or None if the rule is not usable or its value is not in the expected shape."""
    if rule.usable and isinstance(rule.value, dict) and isinstance(rule.value.get("categories"), list):
        return [c for c in rule.value["categories"] if isinstance(c, str)]
    return None


def apply(category: str | None, source: str, rule) -> dict:
    cats = listed(rule)
    confirmed = source in CONFIRMED
    if category in (None, "UNKNOWN"):
        return {"outcome": "needs_category", "state": "Unverified lead", "reasons": ["The category could not be told from the ledger and narration; a person must set it"]}
    rule_state = rule.state
    reasons = []
    if cats is None:
        reasons.append(f"The blocked-credit list is {rule.state}"
                       + ("" if rule.usable else ", so whether this credit is blocked cannot be concluded yet") + ". Amount shown is what is at stake.")
        outcome = "not_blocked" if category == "NONE" else "unconfirmed"
        if category == "NONE":
            reasons.append("The expense is not in any listed category")
        state = rule_state if rule_state != "Verified" else "Could not check"
    else:
        outcome = "blocked" if category in cats else "not_blocked"
        reasons.append(f"{category} is {'on' if outcome == 'blocked' else 'not on'} the blocked list ({rule_state})" if category != "NONE" else "The expense is not in any listed category")
        state = rule_state if confirmed else "Unverified lead"
    if not confirmed:
        reasons.append("The category is a proposal until a mapping is confirmed")
    return {"outcome": outcome, "state": state, "reasons": reasons}
