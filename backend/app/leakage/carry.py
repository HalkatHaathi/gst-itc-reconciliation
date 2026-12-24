"""Carry-forward ledger: credit still unresolved at each month end, kept under the month it first appeared in."""
from . import guard

EXCEPTIONS = ("only_in_books", "mismatched", "mismatch_in_period")


def _index(period: str) -> int:
    return int(period[:4]) * 12 + int(period[5:7])


def roll(conn, tenant_id: int, period: str) -> dict:
    """Adds this month's unresolved credit, then rechecks older open items against the current match results."""
    g = guard.from_db(conn, tenant_id, period)
    for r in g["invoices"]:
        conn.execute(
            "insert into carry_item (tenant_id, book_id, origin_period, amount, last_period) values (%s, %s, %s, %s, %s)"
            " on conflict (tenant_id, book_id) do update set amount = excluded.amount, last_period = greatest(carry_item.last_period, excluded.last_period), state = 'open', resolved_period = null",
            (tenant_id, r["book_id"], period, r["excess"], period))
    current = {r["book_id"] for r in g["invoices"]}
    resolved = 0
    # Only bills that began by this month: signing off an older month again leaves later bills, and how long they have waited, alone.
    for it in conn.execute("select book_id from carry_item where tenant_id = %s and state = 'open' and origin_period <= %s", (tenant_id, period)).fetchall():
        if it["book_id"] in current:
            continue
        s = conn.execute("select status from match_status where side = 'book' and record_id = %s", (it["book_id"],)).fetchone()
        if s and s["status"] in EXCEPTIONS:
            conn.execute("update carry_item set last_period = greatest(last_period, %s) where tenant_id = %s and book_id = %s", (period, tenant_id, it["book_id"]))
        else:
            conn.execute("update carry_item set state = 'resolved', resolved_period = %s where tenant_id = %s and book_id = %s", (period, tenant_id, it["book_id"]))
            resolved += 1
    return {"period": period, "open": conn.execute("select count(*)::int as n from carry_item where tenant_id = %s and state = 'open'", (tenant_id,)).fetchone()["n"], "resolved_now": resolved}


def months_carried(origin: str, last: str) -> int:
    return _index(last) - _index(origin)
