"""The only reader of the planted ground truth. Pipeline code must not import this."""
import json
import re
from datetime import datetime
from pathlib import Path
from decimal import Decimal

from ..match.exact import Rec, match
from ..match.exceptions import ExceptionRecord, exception_records
from ..match.probable import Settings, propose
from .generate import PERIOD, build


def planted_counts(conn, tenant_id: int, period: str = PERIOD) -> dict:
    rows = conn.execute(
        "select primary_cause, count(*) as n from world_truth where tenant_id = %s and period = %s group by 1",
        (tenant_id, period),
    ).fetchall()
    return {r["primary_cause"]: r["n"] for r in rows}


def exact_tier_report(conn, tenant_id: int, period: str = PERIOD) -> dict:
    """How the exact tier did against the planted causes, from the books side.

    precision: of the records it called reconciled, how many are clean and paired with the right portal record.
    recall: of the clean records, how many it called reconciled.
    by_cause: which status each planted cause ended up with.
    """
    base = (
        "from match_status s join book_record b on s.side = 'book' and b.id = s.record_id"
        " join world_truth t on t.tenant_id = b.tenant_id and t.period = b.period and t.book_row = b.row_no"
        " left join portal_record p on p.id = s.partner_id"
        " where s.tenant_id = %s and b.period = %s"
    )
    by_cause: dict = {}
    for r in conn.execute(f"select t.primary_cause as cause, s.status, count(*)::int as n {base} group by 1, 2", (tenant_id, period)):
        by_cause.setdefault(r["cause"], {})[r["status"]] = r["n"]
    row = conn.execute(
        "select count(*) filter (where s.status = 'reconciled' and s.tier = 'exact')::int as called,"
        " count(*) filter (where s.status = 'reconciled' and s.tier = 'exact' and t.primary_cause = 'MATCHED_OK'"
        "   and p.supplier_gstin = t.portal_ctin and p.invoice_no = t.portal_inum)::int as right_,"
        " count(*) filter (where t.primary_cause = 'MATCHED_OK')::int as clean "
        + base, (tenant_id, period),
    ).fetchone()
    return {
        "precision": row["right_"] / row["called"] if row["called"] else None,
        "recall": row["right_"] / row["clean"] if row["clean"] else None,
        "reconciled": row["called"], "clean": row["clean"], "by_cause": by_cause,
    }


def probable_tier_report(conn, tenant_id: int, period: str = PERIOD) -> dict:
    """How the proposals did against the planted causes.

    by_tier: proposals made, and how many pair the book record with the portal record the truth names.
    recall: of the planted invoice-number-format cases, the share that got a correct proposal.
    wrong: proposals that pair a record with the wrong partner, with the planted cause of the book record.
    """
    base = (
        "from match_proposal pr join book_record b on b.id = pr.book_id"
        " join portal_record p on p.id = pr.portal_id"
        " join world_truth t on t.tenant_id = b.tenant_id and t.period = b.period and t.book_row = b.row_no"
        " where pr.tenant_id = %s and b.period = %s"
    )
    right = "(p.supplier_gstin = t.portal_ctin and p.invoice_no = t.portal_inum)"
    by_tier = {r["tier"]: {"proposed": r["n"], "correct": r["right_"]} for r in conn.execute(
        f"select pr.tier, count(*)::int as n, count(*) filter (where {right})::int as right_ {base} group by 1", (tenant_id, period))}
    wrong = {r["cause"]: r["n"] for r in conn.execute(
        f"select t.primary_cause as cause, count(*)::int as n {base} and not {right} group by 1", (tenant_id, period))}
    row = conn.execute(
        f"select count(distinct t.book_row) filter (where {right})::int as found {base} and t.primary_cause = 'INV_NUMBER_FORMAT'",
        (tenant_id, period)).fetchone()
    planted = conn.execute(
        "select count(*)::int as n from world_truth where tenant_id = %s and period = %s and primary_cause = 'INV_NUMBER_FORMAT'",
        (tenant_id, period)).fetchone()["n"]
    total = sum(v["proposed"] for v in by_tier.values())
    return {"by_tier": by_tier, "wrong": wrong, "found": row["found"], "planted": planted,
            "recall": row["found"] / planted if planted else None,
            "precision": sum(v["correct"] for v in by_tier.values()) / total if total else None}


def _recs(world: dict):
    day = lambda s: datetime.strptime(s, "%d-%m-%Y").date()
    books = [Rec(r["row"], "book", PERIOD, "invoice", r["supplier_gstin"], r["invoice_no"], day(r["invoice_date"]),
                 Decimal(r["taxable"]), Decimal(r["igst"]), Decimal(r["cgst"]), Decimal(r["sgst"])) for r in world["register"]]
    portal, pid = [], 0
    for b in world["gstr2b"]["data"]["docdata"]["b2b"]:
        for i in b["inv"]:
            it, pid = i["items"][0], pid + 1
            portal.append(Rec(pid, "portal", PERIOD, "invoice", b["ctin"], i["inum"], day(i["dt"]), Decimal(str(it["txval"])),
                              Decimal(str(it["igst"])), Decimal(str(it["cgst"])), Decimal(str(it["sgst"]))))
    return books, portal


def labelled_exceptions(seed: int, n: int = 812) -> list:
    """Exception records for one seeded world, each with its planted cause, built in memory without a database.

    Records are made exactly as the live pipeline makes them; the label is attached afterwards and is only for scoring.
    """
    world = build(seed, n)
    books, portal = _recs(world)
    results = match(books, portal)
    free = lambda side, recs: [r for r in recs if results[(side, r.id)].partner_id is None and not results[(side, r.id)].duplicate]
    proposals = propose(free("book", books), free("portal", portal), Settings(), frozenset())
    cause = {t["book_row"]: t["primary_cause"] for t in world["truth"]}
    return [(r, cause[r.book_id]) for r in exception_records(books, results, proposals, portal)]


def shifted_cases() -> list:
    """The hand-written shifted set as (ExceptionRecord, label). Only scoring code may call this: it must never reach a prompt,
    a training set or a calibration fit."""
    cases = json.loads((Path(__file__).parent / "shifted_cases.json").read_text())["cases"]
    return [(ExceptionRecord(
        i, c["status"], c.get("duplicate", False), c.get("gstin_valid", True), bool(re.fullmatch(r"[A-Za-z0-9/-]{1,16}", c["invno"])), c["invno"],
        Decimal(c["taxable"]), c.get("deltas", {}), c.get("date_delta_days"), c.get("proposal_tier"), c.get("proposal_candidates", 0)), c["label"])
        for i, c in enumerate(cases, 1)]


def full_exceptions(profile: str, seed: int, n: int, months: int = 6) -> list:
    """(ExceptionRecord, planted cause) for one full-world tenant, built in memory. Same record-making path as the live pipeline."""
    from .full import build_tenant, to_recs
    world = build_tenant(profile, seed, n, months)
    books, portal = to_recs(world)
    results = match(books, portal)
    free = lambda side, recs: [r for r in recs if results[(side, r.id)].partner_id is None and not results[(side, r.id)].duplicate]
    proposals = propose(free("book", books), free("portal", portal), Settings(), frozenset())
    cause = {t["book_row"]: t["primary_cause"] for t in world["truth"] if t["book_row"]}
    return [(r, cause[r.book_id]) for r in exception_records(books, results, proposals, portal)]


def exception_coverage(world: dict) -> dict:
    """For a full world: per planted cause, how many book-side records there are and how many became matching exceptions."""
    from .full import to_recs
    books, portal = to_recs(world)
    results = match(books, portal)
    free = lambda side, recs: [r for r in recs if results[(side, r.id)].partner_id is None and not results[(side, r.id)].duplicate]
    exc = {r.book_id for r in exception_records(books, results, propose(free("book", books), free("portal", portal), Settings(), frozenset()), portal)}
    out: dict = {}
    for t in world["truth"]:
        if t["book_row"]:
            row = out.setdefault(t["primary_cause"], {"records": 0, "exceptions": 0})
            row["records"] += 1
            row["exceptions"] += t["book_row"] in exc
    return out


if __name__ == "__main__":
    import json

    from ..db import connect

    with connect() as c:
        for t in c.execute("select id, name from tenant order by id").fetchall():
            print(t["name"], json.dumps({"exact": exact_tier_report(c, t["id"]), "probable": probable_tier_report(c, t["id"])}, indent=1, sort_keys=True))


SUPPLIER_SIDE = ("SUP_LATE_FILING", "SUP_QRMP_NO_IFF", "SUP_B2C_MISREPORT", "SUP_NO_IRN", "SUP_CANCELLED")


def supplier_side_missing(world: dict) -> list[dict]:
    """Register invoices that are missing from the portal because of something the supplier did or did not do. For scoring only."""
    reg = {r["row"]: r for r in world["register"]}
    out = []
    for t in world["truth"]:
        if t["book_row"] and t["portal_key"] is None and t["primary_cause"] in SUPPLIER_SIDE:
            r = reg[t["book_row"]]
            out.append({"period": r["period"], "gstin": r["supplier_gstin"], "row": r["row"], "cause": t["primary_cause"],
                        "tax": Decimal(r["igst"]) + Decimal(r["cgst"]) + Decimal(r["sgst"])})
    return out


def timing_months(world: dict) -> dict:
    """Register row -> the month the portal shows it in, for invoices the world planted as claimed in one month and on the portal in another."""
    portal = {p["id"]: p["period"] for p in world["portal"]}
    return {t["book_row"]: portal[t["portal_id"]] for t in world["truth"]
            if t["book_row"] and t["portal_id"] in portal and t["primary_cause"] in ("TIM_PERIOD_MISMATCH", "TIM_MONTH_END_NEXT")}
