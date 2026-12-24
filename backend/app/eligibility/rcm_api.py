import random
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..audit import audit, month_changed
from ..auth import User, current_user, require
from ..db import connect
from ..match.run import run_matching
from ..rules.table import lookup
from . import rcm, rcm_eval
from .pay_api import _demo_month, _end, _month

router = APIRouter()
NOTE = "Working paper, not a return. Imports follow the customs record; reverse-charge lines are leads until a person confirms them and the rule list is verified."


class Boe(BaseModel):
    boe_no: str
    icegate_date: date
    igst: Decimal


class Boes(BaseModel):
    records: list[Boe]


@router.post("/api/import-records")
def add_imports(body: Boes, user: User = Depends(require("executive", "approver", "ca"))):
    bad = [b.boe_no for b in body.records if b.igst < 0 or not rcm.key(b.boe_no)]
    if bad:
        raise HTTPException(422, f"Not usable: {', '.join(bad)}")
    with connect() as conn:
        for b in body.records:
            conn.execute("insert into import_record (tenant_id, boe_no, icegate_date, igst) values (%s,%s,%s,%s)"
                         " on conflict (tenant_id, boe_no) do update set icegate_date = excluded.icegate_date, igst = excluded.igst", (user.tenant_id, b.boe_no, b.icegate_date, b.igst))
        audit(conn, user, "import_records.add", "import_record", "batch", None, {"records": len(body.records)})
    return {"added": len(body.records)}


def _run(conn, tenant_id: int, period: str) -> dict:
    imports = {rcm.key(r["boe_no"]): r for r in conn.execute("select boe_no, icegate_date, igst from import_record where tenant_id = %s", (tenant_id,)).fetchall()}
    notified, s94 = lookup(conn, "rcm_notified_services", _end(period), tenant_id), lookup(conn, "rcm_section_9_4", _end(period), tenant_id)
    rows = [rcm.Row(r["id"], r["invoice_no"], r["supplier_gstin"], r["ledger"] or "", r["narration"] or "", r["tax"]) for r in conn.execute(
        "select b.id, b.invoice_no, b.supplier_gstin, b.ledger, b.narration, b.igst + b.cgst + b.sgst as tax from book_record b"
        " join match_status s on s.side = 'book' and s.record_id = b.id where b.tenant_id = %s and b.period = %s and s.status = 'only_in_books' and not s.duplicate and b.doc_type <> 'credit_note' order by b.id", (tenant_id, period)).fetchall()]
    got = rcm.identify(rows, imports, notified, s94, lambda r: rcm.ask(r.ledger, r.narration))
    conn.execute("delete from rcm_result where tenant_id = %s and book_id in (select id from book_record where tenant_id = %s and period = %s)", (tenant_id, tenant_id, period))
    for bid, g in got.items():
        conn.execute("insert into rcm_result (tenant_id, book_id, kind, source, p, rule_key, state, reason) values (%s,%s,%s,%s,%s,%s,%s,%s)", (tenant_id, bid, g["kind"], g["source"], g["p"], g["rule_key"], g["state"], g["reason"]))
    return {"unmatched": len(rows), "recognised": len(got), "imports": sum(g["kind"] == "import" for g in got.values()), "rcm": sum(g["kind"] == "rcm" for g in got.values())}


@router.post("/api/months/{month_id}/rcm-imports/run")
def run(month_id: int, user: User = Depends(require("executive", "approver", "ca"))):
    with connect() as conn:
        period = _month(conn, user, month_id)
        res = _run(conn, user.tenant_id, period)
        month_changed(conn, user, period)
        audit(conn, user, "rcm_imports.run", "month", month_id, None, res)
    return res


@router.get("/api/months/{month_id}/rcm-imports")
def get(month_id: int, user: User = Depends(current_user)):
    with connect() as conn:
        period = _month(conn, user, month_id)
        t = user.tenant_id
        notified, s94 = lookup(conn, "rcm_notified_services", _end(period), t), lookup(conn, "rcm_section_9_4", _end(period), t)
        imp = conn.execute(
            "select i.boe_no, i.icegate_date, i.igst, b.id as book_id, b.period as book_period, b.invoice_date from import_record i"
            " left join book_record b on b.tenant_id = i.tenant_id and regexp_replace(lower(b.invoice_no), '[^a-z0-9]', '', 'g') = regexp_replace(lower(i.boe_no), '[^a-z0-9]', '', 'g')"
            " where i.tenant_id = %s and to_char(i.icegate_date, 'YYYY-MM') = %s order by i.icegate_date, i.boe_no", (t, period)).fetchall()
        rc = conn.execute(
            "select r.book_id, b.invoice_no, b.supplier_name, b.ledger, b.narration, (b.igst + b.cgst + b.sgst)::text as tax, r.source, r.p, r.rule_key, r.state, r.reason"
            " from rcm_result r join book_record b on b.id = r.book_id where r.tenant_id = %s and b.period = %s and r.kind = 'rcm' order by r.book_id", (t, period)).fetchall()
        ran = conn.execute("select count(*) as n from rcm_result r join book_record b on b.id = r.book_id where r.tenant_id = %s and b.period = %s", (t, period)).fetchone()["n"]
        only = conn.execute("select count(*) as n from match_status s join book_record b on s.side = 'book' and b.id = s.record_id where s.tenant_id = %s and b.period = %s and s.status = 'only_in_books'", (t, period)).fetchone()["n"]
    imports = [{"boe_no": i["boe_no"], "icegate_date": i["icegate_date"].isoformat(), "credit_period": period, "igst": f"{i['igst']:.2f}", "in_books": i["book_id"] is not None,
                "note": ("In the customs record but not in the books." if i["book_id"] is None else
                         f"Booked in {i['book_period']}; the credit month is the ICEGATE month, {period}." if i["book_period"] != period else None)} for i in imp]
    return {"period": period, "note": NOTE, "steps": rcm.STEPS,
            "rules": {k: {"state": r.state, "reason": r.reason} for k, r in (("rcm_notified_services", notified), ("rcm_section_9_4", s94))},
            "imports": imports, "imports_igst": f"{sum((Decimal(i['igst']) for i in imports), Decimal(0)):.2f}",
            "rcm": [{**r, "p": float(r["p"]) if r["p"] is not None else None} for r in rc], "rcm_tax": f"{sum((Decimal(r['tax']) for r in rc), Decimal(0)):.2f}",
            "unmatched_after": only - ran, "removed_from_unmatched": ran}


@router.post("/api/months/{month_id}/rcm-imports/synthetic")
def synthetic(month_id: int, user: User = Depends(require("approver", "ca"))):
    """Adds a few made-up import and reverse-charge purchases to this month's books so the screens have something to show. Replaces its earlier ones."""
    with connect() as conn:
        period = _demo_month(conn, user, month_id)
        t, rng = user.tenant_id, random.Random(f"{user.tenant_id}:{period}")
        conn.execute("delete from book_record where tenant_id = %s and invoice_no like 'SYN-%%' and supplier_gstin in ('', 'UNREGISTERED') and period = %s", (t, period))
        conn.execute("delete from import_record where tenant_id = %s and boe_no like 'SYN-BOE%%'", (t,))
        y, m = int(period[:4]), int(period[5:7])
        n = conn.execute("select coalesce(max(row_no), 0) as n from book_record where tenant_id = %s and period = %s", (t, period)).fetchone()["n"]
        made = 0
        for i in range(4):  # imports: booked on the 28th, customs date the next month for the last one, so the timing note shows
            no, igst = f"SYN-BOE-{1000 + i}", Decimal(rng.randint(20000, 90000))
            booked = date(y, m, 28)
            conn.execute("insert into book_record (tenant_id, period, row_no, supplier_name, supplier_gstin, invoice_no, invoice_date, taxable, igst, cgst, sgst, total, ledger, narration)"
                         " values (%s,%s,%s,'Overseas supplier','',%s,%s,%s,%s,0,0,%s,'Imported raw materials','Bill of entry')", (t, period, n + made + 1, no, booked, igst * 5, igst, igst * 6))
            conn.execute("insert into import_record (tenant_id, boe_no, icegate_date, igst) values (%s,%s,%s,%s)", (t, no.replace("BOE-", "BOE"), booked if i < 3 else booked + timedelta(days=4), igst))
            made += 1
        for i, (led, narr) in enumerate((("Freight (GTA)", "Reverse charge purchase, goods transport"), ("Legal fees", "Advocate fee, RCM"), ("Office supplies", "Reverse charge purchase from an unregistered shop"), ("Stationery", "Monthly stationery"))):
            tax = Decimal(rng.randint(2000, 9000))
            conn.execute("insert into book_record (tenant_id, period, row_no, supplier_name, supplier_gstin, invoice_no, invoice_date, taxable, igst, cgst, sgst, total, ledger, narration)"
                         " values (%s,%s,%s,'Unregistered supplier','UNREGISTERED',%s,%s,%s,0,%s,%s,%s,%s,%s)", (t, period, n + made + 1, f"SYN-R-{i}", date(y, m, 10), tax * 10, tax / 2, tax / 2, tax * 11, led, narr))
            made += 1
        run_matching(conn, t)
        audit(conn, user, "rcm_imports.synthetic", "month", month_id, None, {"rows": made})
    return {"rows": made}


@router.get("/api/rcm/eval")
def eval_(user: User = Depends(current_user)):
    return {"synthetic": True, "note": "Planted import and reverse-charge rows among ordinary ones; the rule lists are made up for the exercise.", **rcm_eval.run()}
