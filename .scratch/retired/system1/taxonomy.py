"""The cause taxonomy (spec 01) as Jev criteria. Jev is zero-shot, so these descriptions ARE the training data.

Wording version: v1. Change the text only with a re-run of the eval; the spread across wordings is a reported number.
"""
import os
from dataclasses import dataclass

from . import client

WORDING_VERSION = "v1"

BRANCHES = {
    "SUP": {
        "SUP_LATE_FILING": "The supplier has not filed (or filed after the cut-off) the return that reports this invoice, so it is absent from the portal this month.",
        "SUP_QRMP_NO_IFF": "The supplier files quarterly and did not upload this invoice through the optional monthly facility, so it appears only at quarter end.",
        "SUP_CANCELLED": "The supplier's registration is cancelled or suspended, so the invoice cannot flow through.",
        "SUP_B2C_MISREPORT": "The supplier reported this B2B sale as a sale to an unregistered consumer, so it is not in our credit data.",
        "SUP_TAX_UNPAID": "The supplier reported the invoice but has not paid the tax on it.",
        "SUP_NO_IRN": "A required e-invoice number is missing, so the invoice does not reach the portal.",
    },
    "INV": {
        "INV_WRONG_GSTIN": "The invoice carries a wrong or mistyped GSTIN for the supplier or for us.",
        "INV_NUMBER_FORMAT": "The same invoice is recorded with a differently written number (zeros, separators, case, year part).",
        "INV_DUPLICATE": "The invoice is recorded twice on one side.",
        "INV_VALUE_DIFF": "Both sides have the invoice but the taxable value or tax amount differs.",
    },
    "BUY": {
        "BUY_MANUAL_ENTRY": "Our own data entry mistake in the books (typo in number, amount or party).",
        "BUY_PARTIAL_INVNO": "Our books hold only part of the supplier's invoice number.",
        "BUY_LATE_BOOKING": "We booked the invoice in a later month than the supplier reported it.",
        "BUY_PAYDATE_AS_INVDATE": "We recorded the payment date where the invoice date belongs.",
        "BUY_BULK_JOURNAL": "Several supplier invoices were booked as one combined journal entry.",
    },
    "TIM": {
        "TIM_MONTH_END_NEXT": "An invoice dated at month end was reported by the supplier in the next period.",
        "TIM_ICEGATE_DATE": "An import's date differs between the customs record and our books.",
        "TIM_16_4_LAPSED": "The time limit for claiming credit on this invoice has passed or is about to.",
        "TIM_PERIOD_MISMATCH": "Both sides have the invoice but in different tax periods.",
    },
    "ELG": {
        "ELG_BLOCKED_17_5": "The credit is blocked by law for this kind of purchase.",
        "ELG_MIXED_USE": "The purchase is used for both taxable and exempt supplies, so only part of the credit is allowed.",
        "ELG_180_DAY": "The supplier has not been paid within 180 days, so the credit must be reversed.",
        "ELG_RCM": "The tax is payable by us under reverse charge, so there is no supplier-reported credit to match.",
        "ELG_IMPORT": "This is an import of goods or services whose credit follows customs or reverse-charge records.",
        "ELG_ISD_BRANCH": "The credit belongs to another branch or must be distributed through an input service distributor.",
        "ELG_ECOM_NO_GSTIN": "The purchase was made through an e-commerce operator and the seller's GSTIN is not on the invoice.",
    },
    "PRT": {
        "PRT_IMS_DEEMED_ACCEPT": "An item on the portal's invoice management screen was left untouched and is treated as accepted.",
        "PRT_CREDIT_NOTE_FORCED": "A supplier credit note reduces our credit and could not be held pending.",
    },
}
CLASSES = {c: d for g in BRANCHES.values() for c, d in g.items()}
GROUPS = {
    "SUP": "The cause is on the supplier's side of the filing.",
    "INV": "The cause is in the invoice data itself (number, GSTIN, value, duplicate).",
    "BUY": "The cause is in how our own books recorded the invoice.",
    "TIM": "The cause is timing: periods, dates or deadlines.",
    "ELG": "The credit is not available or only partly available by law.",
    "PRT": "The cause is how the government portal treats the item.",
}
UNKNOWN = "There is not enough evidence to name a cause. Choose this rather than guess."
INSTRUCTIONS = "Choose the single most likely reason why this invoice does not reconcile, using only the evidence in the state."


def _ask(conn, tenant_id, state, criteria, item_id, spec, **kw):
    q = {"cause": {"type": "choice", "instructions": INSTRUCTIONS, "criteria": {**criteria, "UNKNOWN": UNKNOWN}}}
    return client.decide(conn, tenant_id, spec, state, q, item_id=item_id, **kw)


def render_state(supplied: dict) -> str:
    """The text Jev sees for one exception: only the supplied evidence items, each under its id. No names or GSTINs."""
    return "\n".join(f"{k}: {v}" for k, v in supplied.items())


@dataclass
class Cause:
    cause: str
    p: float
    route: str
    reason: str = ""


def choose_cause(conn, tenant_id: int, state, item_id: str | None = None, two_stage: bool | None = None, **kw) -> Cause:
    """Pick a cause class. Single stage asks all 28 plus UNKNOWN at once; two-stage asks the group, then the class in it.

    two_stage defaults to the JEV_CHOICE_MODE environment setting ('single' unless set to 'two_stage'); switch only if
    the probe shows the 28-option question does not work.
    """
    two_stage = os.environ.get("JEV_CHOICE_MODE") == "two_stage" if two_stage is None else two_stage
    if not two_stage:
        d = _ask(conn, tenant_id, state, CLASSES, item_id, "cause", **kw)
        a = d.answers.get("cause")
        return Cause(a.value if a and a.value else "UNKNOWN", a.p if a else 0.0, d.route, d.reason)
    d1 = _ask(conn, tenant_id, state, GROUPS, item_id, "cause.group", **kw)
    a1 = d1.answers.get("cause")
    if d1.route != "system1" or not a1 or a1.value in (None, "UNKNOWN"):
        return Cause("UNKNOWN", a1.p if a1 else 0.0, d1.route, d1.reason)
    d2 = _ask(conn, tenant_id, state, BRANCHES[a1.value], item_id, "cause.class", **kw)
    a2 = d2.answers.get("cause")
    if d2.route != "system1" or not a2 or not a2.value:
        return Cause("UNKNOWN", 0.0, d2.route, d2.reason)
    return Cause(a2.value, a1.p * a2.p, "system1", "")
