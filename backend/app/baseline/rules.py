"""Rules-only baseline: a fixed decision list over the exception record. No learning."""
from ..match.exceptions import ExceptionRecord

PROPOSAL_CAUSE = {"normalised_number": "INV_NUMBER_FORMAT", "value_date": "INV_NUMBER_FORMAT", "gstin_fix": "INV_WRONG_GSTIN"}


def predict(r: ExceptionRecord) -> str:
    if r.status == "mismatched":
        return "INV_VALUE_DIFF"
    if r.status == "mismatch_in_period":
        return "TIM_PERIOD_MISMATCH"
    if r.status != "only_in_books":
        return "UNKNOWN"
    if r.duplicate:
        return "INV_DUPLICATE"
    if not r.gstin_valid:
        return "INV_WRONG_GSTIN"
    if r.proposal_tier:
        return PROPOSAL_CAUSE[r.proposal_tier]
    # Default: nothing else explains the gap, so the supplier probably has not filed. This is the "supplier-late" default
    # the spec warns about; the per-class numbers show how often it is wrong once more causes exist.
    return "SUP_LATE_FILING"
