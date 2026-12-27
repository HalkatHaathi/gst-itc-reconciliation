"""Routing policy: where an explanation goes depends on probability, the abstain class, and structural conflicts."""

# Causes that need a portal record to be absent, and causes that need one to be present. Structure, not law.
NEEDS_ABSENT = {"SUP_LATE_FILING", "SUP_QRMP_NO_IFF", "SUP_CANCELLED", "SUP_B2C_MISREPORT", "SUP_NO_IRN"}
NEEDS_PAIRED = {"INV_VALUE_DIFF", "TIM_PERIOD_MISMATCH"}
# Causes that say the books entry is a miswritten copy of a portal record, so a look-alike must have been found there.
NEEDS_LOOKALIKE = {"INV_NUMBER_FORMAT", "INV_WRONG_GSTIN", "BUY_MANUAL_ENTRY", "BUY_PARTIAL_INVNO"}


def settle(cause: str, p: float, status: str, duplicate: bool, supplier: str, lookalike: bool) -> tuple[str, float]:
    """What the records themselves already prove beats what a model guesses from wording.

    supplier: 'not_filed' when a source says the supplier has not filed, 'in_2b' when other invoices of theirs are on the portal this month,
    'absent' when none are. A missing invoice looks the same whether the supplier is late, left it out or never made the sale, so without
    a source nobody is told that a supplier is late. Nor can the records tell reverse charge, an import, a marketplace order or a bulk
    journal apart from any other missing invoice: the model would be guessing from the style of the number.
    """
    if duplicate:
        return "INV_DUPLICATE", 1.0
    if status == "mismatch_in_period" and cause != "INV_VALUE_DIFF":
        return "TIM_PERIOD_MISMATCH", 1.0  # why the months differ is not in the records
    if status == "only_in_books" and not (lookalike and cause in NEEDS_LOOKALIKE):
        return ("SUP_LATE_FILING", 1.0) if supplier == "not_filed" and not lookalike else ("UNKNOWN", p)
    return cause, p


def conflict(cause: str, status: str) -> str | None:
    paired = status in ("mismatched", "mismatch_in_period")
    if paired and cause in NEEDS_ABSENT:
        return f"{cause} says the invoice is missing from the portal, but a portal record is paired with it"
    if not paired and cause in NEEDS_PAIRED:
        return f"{cause} needs a portal record to compare with, but none is paired"
    return None


def route(cause: str, p: float, status: str, high: float, low: float, calibrated: bool = True) -> tuple[str, str]:
    """Returns (queue, reason). Queues: proposal (a person still approves), second_opinion, human."""
    if cause == "UNKNOWN":
        return "human", "No cause could be named with enough evidence"
    clash = conflict(cause, status)
    if clash:
        return "human", f"Rule conflict: {clash}"
    if p < low:
        return "human", f"Probability {p:.2f} is below the low threshold {low:.2f}"
    if p < high:
        return "second_opinion", f"Probability {p:.2f} is between the thresholds {low:.2f} and {high:.2f}; a person should check it, or ask a stronger model"
    if not calibrated:
        return "second_opinion", f"Probability {p:.2f} would be a proposal, but the thresholds were calibrated for a different model version; recalibrate before this route reopens"
    return "proposal", f"Probability {p:.2f} is at or above the high threshold {high:.2f}"
