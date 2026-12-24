"""Payment-ageing arithmetic for the reversal and reclaim worksheet. Pure: invoices, payments and rule values go in, dated lines come out.

Two rules, both read from the rule table by the caller (never typed here):
 * rule_37_days: if the supplier is not paid within N days of the invoice date, the credit on the unpaid share is reversed on the next day
   and the matching share is reclaimed on the date each later payment is made.
 * rule_37a_cutoff: if the supplier has not paid the tax by a date after the financial year end, the whole credit is reversed on that date and
   reclaimed on the day the supplier pays.
Assumption to confirm with a CA: a payment is applied to the tax and the taxable value in proportion.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from ..leakage.ageing import deadline_for

CENT = Decimal("0.01")


def q(x: Decimal) -> Decimal:
    return x.quantize(CENT, ROUND_HALF_UP)


@dataclass
class Inv:
    book_id: int
    invoice_no: str
    supplier_gstin: str
    invoice_date: date
    total: Decimal
    tax: Decimal


@dataclass
class Pay:
    paid_on: date
    amount: Decimal
    source: str = "ledger"


def days_ok(value) -> int | None:
    d = value.get("days") if isinstance(value, dict) else None
    return d if isinstance(d, int) and not isinstance(d, bool) and d > 0 else None


def cutoff_ok(value) -> bool:
    return isinstance(value, dict) and all(isinstance(value.get(k), int) and not isinstance(value.get(k), bool) for k in ("month", "day")) and 1 <= value["month"] <= 12 and 1 <= value["day"] <= 31


def paid_by(pays: list[Pay], on: date) -> Decimal:
    return sum((p.amount for p in pays if p.paid_on <= on), Decimal(0))


def rule_37_lines(inv: Inv, pays: list[Pay], days: int, as_of: date) -> list[dict]:
    """Every line dated on or before as_of. A payment on the due date is in time."""
    if inv.total <= 0 or inv.tax <= 0:
        return []
    due = inv.invoice_date + timedelta(days=days)
    reverse_on = due + timedelta(days=1)
    if as_of < reverse_on:
        return []
    unpaid = inv.total - paid_by(pays, due)
    if unpaid <= 0:
        return []
    reverse = q(inv.tax * unpaid / inv.total)
    lines = [{"kind": "reverse", "rule": "rule_37_days", "date": reverse_on, "amount": reverse, "due": due, "source": None}]
    left, reclaimed = unpaid, Decimal(0)
    for p in sorted((p for p in pays if due < p.paid_on <= as_of), key=lambda p: p.paid_on):
        share = min(p.amount, left)
        if share <= 0:
            break
        left -= share
        amt = reverse - reclaimed if left <= 0 else q(inv.tax * share / inv.total)  # the last payment takes the remainder, so cents never leak
        reclaimed += amt
        lines.append({"kind": "reclaim", "rule": "rule_37_days", "date": p.paid_on, "amount": amt, "due": due, "source": p.source})
    return lines


def rule_37a_lines(inv: Inv, supplier_paid_on: date | None, cutoff_value: dict, as_of: date) -> list[dict]:
    cutoff = deadline_for(inv.invoice_date, cutoff_value)
    if inv.tax <= 0 or as_of < cutoff or (supplier_paid_on is not None and supplier_paid_on <= cutoff):
        return []
    lines = [{"kind": "reverse", "rule": "rule_37a_cutoff", "date": cutoff, "amount": q(inv.tax), "due": cutoff, "source": None}]
    if supplier_paid_on is not None and supplier_paid_on <= as_of:
        lines.append({"kind": "reclaim", "rule": "rule_37a_cutoff", "date": supplier_paid_on, "amount": q(inv.tax), "due": cutoff, "source": "supplier tax status"})
    return lines


def unpaid_share(inv: Inv, pays: list[Pay], as_of: date) -> Decimal:
    return max(inv.total - paid_by(pays, as_of), Decimal(0))
