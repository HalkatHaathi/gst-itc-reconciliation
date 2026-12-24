"""Arithmetic for a notice about excess credit. Decimals and dates only; no model, no law value (the reply period comes from the rule table)."""
from datetime import date, timedelta
from decimal import Decimal

CENT = Decimal("0.01")


def month_of(d: date) -> str:
    return f"{d.year}-{d.month:02d}"


def months_up_to(periods: list[str], period: str) -> list[str]:
    return sorted(p for p in set(periods) if p <= period)


def gaps(periods: list[str], period: str) -> list[str]:
    """Months missing between the first month held and the notice month."""
    have = months_up_to(periods, period)
    if not have:
        return []
    y, m = int(have[0][:4]), int(have[0][5:7])
    out = []
    while f"{y}-{m:02d}" <= period:
        if f"{y}-{m:02d}" not in have:
            out.append(f"{y}-{m:02d}")
        y, m = y + (m == 12), m % 12 + 1
    return out


def belongs_to(invoice_date: date, partner_period: str | None) -> str:
    """The month an excess invoice belongs to: where the portal shows it, else the month of the invoice."""
    return partner_period or month_of(invoice_date)


def attribute(excess_rows: list[dict], period: str, partner_period: dict) -> list[dict]:
    """Adds belongs_to and a plain statement of what the difference is. `partner_period` maps book id to the month the portal shows the invoice, if any."""
    out = []
    for r in excess_rows:
        pp = partner_period.get(r["book_id"])
        b = belongs_to(date.fromisoformat(r["invoice_date"]), pp)
        what = (f"On the portal under {pp}, so claimed here a different month from the one it appears in" if pp and pp != period
                else "Not on the portal for any month held" if not pp else "On the portal this month with less credit than claimed or marked not available")
        out.append({**r, "belongs_to": b, "portal_month": pp, "what": what})
    return out


def cumulative(rows: list[dict]) -> dict:
    """rows: per month claimed, supported, excess, unclaimed (strings or Decimals). Across the months, credit offered on the portal but not claimed offsets credit claimed without support."""
    d = lambda k: sum((Decimal(str(r[k])) for r in rows), Decimal(0))
    claimed, supported, excess, unclaimed = d("claimed"), d("supported"), d("excess"), d("unclaimed")
    return {"claimed": f"{claimed:.2f}", "supported": f"{supported:.2f}", "excess": f"{excess:.2f}", "unclaimed_on_portal": f"{unclaimed:.2f}",
            "net_excess": f"{max(excess - unclaimed, Decimal(0)):.2f}"}


def deadline_from(served_on: date, days: int) -> date:
    return served_on + timedelta(days=days)


def days_left(deadline: date, today: date) -> int:
    """Negative when the deadline has passed."""
    return (deadline - today).days
