"""The onboarding questionnaire: what a tenant can say about how it works. Each answer is checked here, not in the page."""


def _num(v):
    return not isinstance(v, bool) and isinstance(v, (int, float)) and v >= 0


def _str_map(v):
    return isinstance(v, dict) and all(isinstance(k, str) and k.strip() and isinstance(x, str) and x.strip() for k, x in v.items())


def _deadline(v):
    return isinstance(v, dict) and set(v) == {"month", "day"} and all(isinstance(x, int) and not isinstance(x, bool) for x in v.values()) and 1 <= v["month"] <= 12 and 1 <= v["day"] <= 31


# key, question, kind (for the page), check, what a valid answer looks like, whether the answer interacts with a law value
QUESTIONS = [
    {"key": "ims_handling", "effect": "Reviewing one at a time turns off accepting many records with one click.", "text": "How are supplier records in the invoice management screen handled?", "kind": "choice", "choices": ["accept_verified_only", "review_all"], "law": False,
     "ok": lambda v: v in ("accept_verified_only", "review_all")},
    {"key": "value_tolerance_rupees", "effect": "Bills that differ by no more than this count as the same. The lower amount is claimed. 1 if left empty, at most 100.", "text": "Largest rupee difference you will treat as a rounding difference.", "kind": "number", "law": False, "ok": lambda v: _num(v) and v <= 100},
    {"key": "approval_limit_rupees", "effect": "Above this, only an approver or the owner can confirm a match or settle a bill.", "text": "Rupee amount above which a decision needs a second look.", "kind": "number", "law": False, "ok": _num},
    {"key": "ledger_category_map", "effect": "Used to decide which purchases can be claimed, so the supplier question is not asked for them.", "text": "Which expense category does each ledger belong to?", "kind": "map", "law": False, "ok": _str_map},
    {"key": "vendor_handling", "effect": "The note is shown beside that supplier's bills.", "text": "Anything special about a vendor?", "kind": "map", "law": False, "ok": _str_map},
    {"key": "ims_credit_notes_may_stay_pending", "effect": "If no, credit notes must be accepted or rejected.", "text": "May credit notes be kept pending in the invoice management screen?", "kind": "bool", "law": True, "ok": lambda v: isinstance(v, bool)},
    {"key": "ims_cutoff_day", "effect": "Shown as your planned day on the invoice management screen.", "text": "Day of the month you plan your invoice management decisions around.", "kind": "number", "law": True,
     "ok": lambda v: isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 28},
    {"key": "claim_deadline", "effect": "The \"claim by\" dates use this when it is earlier than the law's date.", "text": "Last date you allow yourselves to claim an invoice's credit.", "kind": "json", "law": True, "ok": _deadline},
    {"key": "claim_threshold_rupees", "effect": "The month is flagged under Credit at risk when the books claim more than this above the portal.", "text": "Rupee excess of claimed over supported credit at which you flag a month.", "kind": "number", "law": True, "ok": _num},
    {"key": "always_claim_categories", "effect": "A check only: you are warned if one of these is on the law's blocked list.", "text": "Categories you always claim in full.", "kind": "list", "law": True,
     "ok": lambda v: isinstance(v, list) and all(isinstance(x, str) and x.strip() for x in v)},
]
BY_KEY = {q["key"]: q for q in QUESTIONS}


def validate(answers: dict) -> list[str]:
    errors = []
    for k, v in answers.items():
        q = BY_KEY.get(k)
        errors.append(f"{k}: not a question we ask" if q is None else None if q["ok"](v) else f"{k}: the answer is not valid for this question")
    return [e for e in errors if e]


def public() -> list[dict]:
    return [{k: v for k, v in q.items() if k != "ok"} for q in QUESTIONS]
