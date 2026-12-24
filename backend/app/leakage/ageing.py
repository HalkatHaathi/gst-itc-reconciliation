"""Unclaimed and unmatched credit by age, against the claim-deadline rule from the rule table.

The deadline comes only from a Verified rule row shaped {"month": m, "day": d}, read as that day of the calendar year in which the
financial year of the invoice ends (when the month is April or later) or the year after (January to March). That shape is this
project's encoding and the CA confirms it along with the value. Until then no deadline or countdown is computed.
"""
import calendar
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

# Display edges for the age table. They are not a legal period.
EDGES = [(0, 30, "0 to 30 days"), (31, 60, "31 to 60 days"), (61, 90, "61 to 90 days"), (91, 120, "91 to 120 days"), (121, 365, "121 to 365 days"), (366, None, "over 365 days")]
SOON = 30


@dataclass(frozen=True)
class AtRisk:
    book_id: int
    invoice_date: date
    amount: Decimal


def _usable(value) -> bool:
    return (isinstance(value, dict) and isinstance(value.get("month"), int) and isinstance(value.get("day"), int)
            and 1 <= value["month"] <= 12 and 1 <= value["day"] <= calendar.monthrange(2024, value["month"])[1])


def deadline_for(invoice_date: date, value: dict) -> date:
    fy_end = invoice_date.year + 1 if invoice_date.month >= 4 else invoice_date.year
    year = fy_end if value["month"] >= 4 else fy_end + 1
    return date(year, value["month"], min(value["day"], calendar.monthrange(year, value["month"])[1]))


def _total(xs) -> Decimal:
    return sum((x for x in xs), Decimal(0))


def build(at_risk: list[AtRisk], as_of: date, rule) -> dict:
    usable = rule.usable and _usable(rule.value)
    reason = rule.reason if not rule.usable else ("" if usable else "The verified value is not in a usable form (expected a month and a day)")
    items = []
    for a in at_risk:
        dl = deadline_for(a.invoice_date, rule.value) if usable else None
        items.append({"book_id": a.book_id, "invoice_date": a.invoice_date.isoformat(), "amount": f"{a.amount:.2f}", "age_days": max((as_of - a.invoice_date).days, 0),
                      "deadline": dl.isoformat() if dl else None, "days_left": (dl - as_of).days if dl else None})
    buckets = []
    for lo, hi, label in EDGES:
        mine = [(i, a) for i, a in zip(items, at_risk) if i["age_days"] >= lo and (hi is None or i["age_days"] <= hi)]
        buckets.append({"label": label, "count": len(mine), "amount": f"{_total(a.amount for _, a in mine):.2f}"})

    def share(pick):
        if not usable:
            return None
        mine = [a for i, a in zip(items, at_risk) if pick(i["days_left"])]
        return {"count": len(mine), "amount": f"{_total(a.amount for a in mine):.2f}"}

    return {"as_of": as_of.isoformat(), "deadline_rule": {"key": rule.key, "state": rule.state, "reason": reason, "value": rule.value if usable else None},
            "total": f"{_total(a.amount for a in at_risk):.2f}", "buckets": buckets, "items": items,
            "lapsed": share(lambda d: d < 0), "due_within_30_days": share(lambda d: 0 <= d <= SOON)}
