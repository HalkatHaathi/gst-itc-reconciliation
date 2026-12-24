"""The simulated supplier-filing feed. How an early view of a supplier's return can be had legitimately is unchecked, so this stands in for it:
a filing shows up only after a lag, and some suppliers are simply not visible. Every consumer must label what it gets from here as simulated."""
import hashlib
from datetime import date, timedelta

LAG_DAYS = 2
GAP = 0.15


def _gap(seed: str, gstin: str, period: str) -> bool:
    return int(hashlib.sha256(f"{seed}:{gstin}:{period}".encode()).hexdigest(), 16) % 1000 < GAP * 1000


def observe(filed_on: date | None, as_of: date, seed: str, gstin: str, period: str) -> dict:
    """filed_on is when the supplier really filed (None: not yet). Returns what the feed would show on as_of."""
    if _gap(seed, gstin, period):
        return {"state": "unknown", "filed_on": None}
    if filed_on is not None and filed_on + timedelta(days=LAG_DAYS) <= as_of:
        return {"state": "filed", "filed_on": filed_on}
    return {"state": "not_filed", "filed_on": None}
