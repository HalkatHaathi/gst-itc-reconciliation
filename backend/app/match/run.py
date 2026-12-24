import json
from decimal import Decimal

from psycopg.types.json import Jsonb

from ..policy import check as policy
from .exact import ROUNDING, Rec, Result, match, pair
from .probable import Settings, propose

COLUMNS = "id, period, doc_type, supplier_gstin, invoice_no, invoice_date, taxable, igst, cgst, sgst"


def _recs(conn, table: str, side: str, tenant_id: int) -> list[Rec]:
    rows = conn.execute(f"select {COLUMNS} from {table} where tenant_id = %s order by id", (tenant_id,)).fetchall()
    return [Rec(r["id"], side, r["period"], r["doc_type"], r["supplier_gstin"], r["invoice_no"], r["invoice_date"],
                r["taxable"], r["igst"], r["cgst"], r["sgst"]) for r in rows]


def tolerance(conn, tenant_id: int, default: Decimal = ROUNDING) -> Decimal:
    """Rupees two amounts may differ by and still be the same amount: the company's policy, else the default. The credit used is always the lower of the two."""
    v = policy.current(conn, tenant_id)[1].get("value_tolerance_rupees")
    return default if v is None else Decimal(str(v))


def load_settings(conn, tenant_id: int) -> Settings:
    conn.execute("insert into match_settings (tenant_id) values (%s) on conflict do nothing", (tenant_id,))
    r = conn.execute("select value_abs, value_pct, date_days, tiers from match_settings where tenant_id = %s", (tenant_id,)).fetchone()
    return Settings(tolerance(conn, tenant_id, Decimal(r["value_abs"])), Decimal(r["value_pct"]), r["date_days"], tuple(r["tiers"]))


def summarise(results) -> dict:
    """Reconciled, mismatched, mismatch-in-period and only-in-books count books; only-on-portal counts portal records."""
    out = dict.fromkeys(("reconciled", "mismatched", "only_in_books", "only_on_portal", "mismatch_in_period"), 0)
    for (side, _), r in results.items():
        if side == "book" or r.status == "only_on_portal":
            out[r.status] += 1
    return out


def _unpaired(results, side: str, recs: list[Rec]) -> list[Rec]:
    return [r for r in recs if results[(side, r.id)].partner_id is None and not results[(side, r.id)].duplicate]


def run_matching(conn, tenant_id: int) -> dict:
    """Replaces this tenant's results with a fresh run and returns the summary.

    People's earlier decisions are kept: confirmed pairs are applied again, rejected pairs are never proposed again,
    and pending proposals keep their ids so an open review screen stays valid.
    """
    conn.execute("select pg_advisory_xact_lock(hashtext('match'), %s)", (tenant_id,))  # two changes in one company at once: the second waits instead of failing
    books, portal = _recs(conn, "book_record", "book", tenant_id), _recs(conn, "portal_record", "portal", tenant_id)
    rounding = tolerance(conn, tenant_id)
    results = match(books, portal, rounding)
    bidx, pidx = {r.id: r for r in books}, {r.id: r for r in portal}

    decided = conn.execute(
        "select book_id, portal_id, state, tier from match_proposal where tenant_id = %s and state <> 'pending'", (tenant_id,)
    ).fetchall()
    for d in (d for d in decided if d["state"] == "confirmed"):
        bk, pk = ("book", d["book_id"]), ("portal", d["portal_id"])
        # A confirmed pair is skipped if either record has since been paired some other way.
        if all(k in results and results[k].partner_id is None and not results[k].duplicate for k in (bk, pk)):
            res = pair(bidx[d["book_id"]], pidx[d["portal_id"]], rounding)
            for key, partner in ((bk, d["portal_id"]), (pk, d["book_id"])):
                results[key] = Result(res.status, partner, f"confirmed:{d['tier']}", False, {**results[key].features, **res.features, "reviewed": True})
    rejected = {(d["book_id"], d["portal_id"]) for d in decided if d["state"] == "rejected"}

    fresh = propose(_unpaired(results, "book", books), _unpaired(results, "portal", portal), load_settings(conn, tenant_id), rejected)
    keep = {(p.book_id, p.portal_id) for p in fresh}
    stale = [r["id"] for r in conn.execute(
        "select id, book_id, portal_id from match_proposal where tenant_id = %s and state = 'pending'", (tenant_id,)
    ).fetchall() if (r["book_id"], r["portal_id"]) not in keep]
    conn.execute("delete from match_proposal where id = any(%s)", (stale,))
    conn.cursor().executemany(
        "insert into match_proposal (tenant_id, book_id, portal_id, tier, score, evidence) values (%s, %s, %s, %s, %s, %s)"
        " on conflict (tenant_id, book_id, portal_id) do update set tier = excluded.tier, score = excluded.score,"
        " evidence = excluded.evidence where match_proposal.state = 'pending'",
        [(tenant_id, p.book_id, p.portal_id, p.tier, p.score, Jsonb(p.evidence)) for p in fresh],
    )

    # Write only what changed: one new bill should not rewrite years of results.
    was = {(r["side"], r["record_id"]): (r["status"], r["partner_id"], r["tier"], r["duplicate"], r["features"])
           for r in conn.execute("select side, record_id, status, partner_id, tier, duplicate, features from match_status where tenant_id = %s", (tenant_id,)).fetchall()}
    now = {k: (r.status, r.partner_id, r.tier, r.duplicate, json.loads(json.dumps(r.features))) for k, r in results.items()}  # as the database gives it back
    for side in ("book", "portal"):
        conn.execute("delete from match_status where tenant_id = %s and side = %s and record_id = any(%s)", (tenant_id, side, [rid for s, rid in was.keys() - now.keys() if s == side]))
    conn.cursor().executemany(
        "insert into match_status (tenant_id, side, record_id, status, partner_id, tier, duplicate, features) values (%s, %s, %s, %s, %s, %s, %s, %s)"
        " on conflict (side, record_id) do update set status = excluded.status, partner_id = excluded.partner_id, tier = excluded.tier, duplicate = excluded.duplicate, features = excluded.features",
        [(tenant_id, side, rid, *v[:4], Jsonb(v[4])) for (side, rid), v in now.items() if was.get((side, rid)) != v],
    )
    return summarise(results)
