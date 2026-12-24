import csv
import io
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from ..audit import audit
from ..auth import User, current_user, require
from ..db import connect
from ..eligibility.pay_api import _end, _month
from ..gstin import valid
from ..rules.table import lookup
from . import evalset, feed, risk

router = APIRouter()
WHO = ("executive", "approver", "ca")
BANNER = "SIMULATED supplier filing feed. How to see a supplier's return early and legitimately is not confirmed, so these early alerts are leads, not facts."
NEVER = "Composition suppliers, reverse-charge purchases and imports are never chased."


class SupplierIn(BaseModel):
    gstin: str
    scheme: str | None = Field(default=None, pattern="^(regular|composition)$")
    status: str | None = Field(default=None, pattern="^(active|cancelled|unknown)$")
    source_checked: str | None = None
    frequency: str | None = Field(default=None, pattern="^(monthly|quarterly)$")
    einvoice_mandated: bool | None = None


@router.put("/api/suppliers")
def put_supplier(body: SupplierIn, user: User = Depends(require(*WHO))):
    """A cancelled or active status is Verified only when the source checked is named; otherwise it stays Could not check."""
    with connect() as conn:
        if not conn.execute("select 1 from book_record where tenant_id = %s and supplier_gstin = %s limit 1", (user.tenant_id, body.gstin)).fetchone():
            raise HTTPException(404, "No invoice from this supplier")
        before = conn.execute("select scheme, status, status_state, frequency, einvoice_mandated from supplier where tenant_id = %s and gstin = %s", (user.tenant_id, body.gstin)).fetchone()
        conn.execute("insert into supplier (tenant_id, gstin) values (%s,%s) on conflict do nothing", (user.tenant_id, body.gstin))
        if body.scheme:
            conn.execute("update supplier set scheme = %s where tenant_id = %s and gstin = %s", (body.scheme, user.tenant_id, body.gstin))
        if body.status:
            src = (body.source_checked or "").strip()
            conn.execute("update supplier set status = %s, status_state = %s, status_source = %s where tenant_id = %s and gstin = %s",
                         (body.status, "Verified" if src and body.status != "unknown" else "Could not check", src or None, user.tenant_id, body.gstin))
        if body.frequency:
            conn.execute("update supplier set frequency = %s where tenant_id = %s and gstin = %s", (body.frequency, user.tenant_id, body.gstin))
        if body.einvoice_mandated is not None:
            conn.execute("update supplier set einvoice_mandated = %s where tenant_id = %s and gstin = %s", (body.einvoice_mandated, user.tenant_id, body.gstin))
        after = conn.execute("select scheme, status, status_state, frequency, einvoice_mandated from supplier where tenant_id = %s and gstin = %s", (user.tenant_id, body.gstin)).fetchone()
        audit(conn, user, "supplier.set", "supplier", body.gstin, before, after)
    return after


class Setting(BaseModel):
    early_alert_day: int | None = Field(default=None, ge=1, le=28)
    language: str | None = Field(default=None, pattern="^(en|hi)$")
    tone: str | None = Field(default=None, pattern="^(polite|firm)$")
    sender: str | None = Field(default=None, min_length=1, max_length=80)


@router.put("/api/chase/setting")
def put_setting(body: Setting, user: User = Depends(require("approver", "ca"))):
    with connect() as conn:
        conn.execute("insert into chase_setting (tenant_id) values (%s) on conflict do nothing", (user.tenant_id,))
        for k, v in body.model_dump(exclude_none=True).items():
            conn.execute(f"update chase_setting set {k} = %s where tenant_id = %s", (v, user.tenant_id))
        audit(conn, user, "chase.setting", "tenant", user.tenant_id, None, body.model_dump(exclude_none=True))
    return body


def _day(conn, tenant_id: int) -> int:
    r = conn.execute("select early_alert_day from chase_setting where tenant_id = %s", (tenant_id,)).fetchone()
    return r["early_alert_day"] if r else 9


def _as_of(period: str, day: int) -> date:
    y, m = int(period[:4]), int(period[5:7])
    return date(y + (m == 12), m % 12 + 1, day)


@router.post("/api/months/{month_id}/supplier-feed/simulate")
def simulate(month_id: int, user: User = Depends(require("approver", "ca"))):
    """Makes up what an early feed would show for this month's suppliers on the early-alert day: it learns of a filing only after a lag and cannot see some suppliers."""
    with connect() as conn:
        period = _month(conn, user, month_id)
        as_of = _as_of(period, _day(conn, user.tenant_id))
        sups = conn.execute("select distinct supplier_gstin as g from book_record where tenant_id = %s and period = %s and supplier_gstin <> ''", (user.tenant_id, period)).fetchall()
        filed = {r["g"]: r["d"] for r in conn.execute("select supplier_gstin as g, min(supplier_filing_date) as d from portal_record where tenant_id = %s and period = %s group by 1", (user.tenant_id, period)).fetchall()}
        n = 0
        for s in sups:
            o = feed.observe(filed.get(s["g"]), as_of, f"{user.tenant_id}", s["g"], period)
            conn.execute("insert into supplier_filing (tenant_id, gstin, period, state, filed_on, source, as_of) values (%s,%s,%s,%s,%s,'simulated',%s)"
                         " on conflict (tenant_id, gstin, period) do update set state = excluded.state, filed_on = excluded.filed_on, as_of = excluded.as_of", (user.tenant_id, s["g"], period, o["state"], o["filed_on"], as_of))
            n += 1
        audit(conn, user, "supplier_feed.simulate", "month", month_id, None, {"suppliers": n, "as_of": as_of.isoformat()})
    return {"suppliers": n, "as_of": as_of.isoformat(), "banner": BANNER}


def build_items(conn, tenant_id: int, period: str) -> list[dict]:
    end = _end(period)
    ew = lookup(conn, "eway_threshold", end, tenant_id)
    ew_value = ew.value.get("rupees") if ew.usable and isinstance(ew.value, dict) and isinstance(ew.value.get("rupees"), (int, float)) else None
    rows = conn.execute(
        "select b.id, b.invoice_no, b.supplier_name, b.supplier_gstin, b.total, b.igst + b.cgst + b.sgst as tax, b.irn from book_record b"
        " join match_status s on s.side = 'book' and s.record_id = b.id"
        " where b.tenant_id = %s and b.period = %s and s.status = 'only_in_books' and not s.duplicate and b.doc_type <> 'credit_note'"
        " and not exists (select 1 from work_item w where w.side = 'book' and w.record_id = b.id and w.resolution = 'not_claiming')"
        " and not exists (select 1 from rcm_result r where r.book_id = b.id)"
        # a likely pair waits for the person to confirm it first: the supplier may have reported it under a slightly different number
        " and not exists (select 1 from match_proposal m where m.book_id = b.id and m.state = 'pending') order by b.id", (tenant_id, period)).fetchall()
    sup = {r["gstin"]: r for r in conn.execute("select * from supplier where tenant_id = %s", (tenant_id,)).fetchall()}
    fed = {r["gstin"]: r for r in conn.execute("select gstin, state from supplier_filing where tenant_id = %s and period = %s", (tenant_id, period)).fetchall()}
    reported = {r["g"] for r in conn.execute("select distinct supplier_gstin as g from portal_record where tenant_id = %s and period = %s", (tenant_id, period)).fetchall()}
    prior = {}
    for r in conn.execute("select gstin, period, state from supplier_filing where tenant_id = %s and period < %s order by period", (tenant_id, period)).fetchall():
        prior.setdefault(r["gstin"], []).append(r["state"] == "not_filed")
    eway = {(r["supplier_gstin"], r["invoice_no"]) for r in conn.execute("select supplier_gstin, invoice_no from eway_bill where tenant_id = %s", (tenant_id,)).fetchall()}
    by: dict = {}
    for r in rows:
        g = r["supplier_gstin"]
        if not g or g == "UNREGISTERED":  # unregistered suppliers have no return to chase
            continue
        by.setdefault(g, []).append(r)
    items = []
    for g, invs in by.items():
        sr = sup.get(g)
        if sr and sr["scheme"] == "composition":
            continue
        s = risk.Supplier(g, invs[0]["supplier_name"], sr["status"] if sr else "unknown", "regular", sr["frequency"] if sr else "monthly", bool(sr and sr["einvoice_mandated"]),
                          prior.get(g, []), [], fed[g]["state"] if g in fed else "unknown")
        no_irn = [i for i in invs if i["irn"] == ""]
        s.irn_missing_share = len(no_irn) / len(invs)
        score = risk.rules_score(risk.features(s))
        flags = []
        if s.einvoice_mandated and no_irn:
            flags.append({"flag": "no_irn", "invoices": [i["invoice_no"] for i in no_irn]})
        if ew_value is not None:
            lacking = [i["invoice_no"] for i in invs if i["total"] >= Decimal(str(ew_value)) and (g, i["invoice_no"]) not in eway]
            if lacking:
                flags.append({"flag": "no_eway_bill", "invoices": lacking})
        elif ew.state != "Verified":
            flags.append({"flag": "eway_not_checked", "why": f"The e-way bill value is {ew.state}"})
        ask = risk.ask_type(s, bool(s.einvoice_mandated and no_irn), valid(g), g in reported)
        items.append({"supplier_gstin": g, "supplier_name": s.name, "ask_type": ask, "invoices": [{"invoice_no": i["invoice_no"], "tax": f"{i['tax']:.2f}"} for i in invs],
                      "at_stake": sum((i["tax"] for i in invs), Decimal(0)), "risk": round(score, 4), "reasons": risk.reasons(s), "flags": flags,
                      "feed_state": s.feed if g in fed else "no feed", "status_state": sr["status_state"] if sr else "Could not check"})
    items.sort(key=lambda x: -(x["risk"] * float(x["at_stake"])))
    return items


@router.post("/api/months/{month_id}/chase/build")
def build(month_id: int, user: User = Depends(require(*WHO))):
    with connect() as conn:
        period = _month(conn, user, month_id)
        items = build_items(conn, user.tenant_id, period)
        from psycopg.types.json import Jsonb
        # a message that went out may have a supplier's answer on it, so its item stays
        conn.execute("delete from chase_item i where tenant_id = %s and period = %s and state = 'proposed'"
                     " and not exists (select 1 from chase_message m where m.chase_item_id = i.id and m.state in ('approved', 'copied'))", (user.tenant_id, period))
        for i in items:
            if conn.execute("select 1 from chase_item where tenant_id = %s and period = %s and supplier_gstin = %s and ask_type = %s", (user.tenant_id, period, i["supplier_gstin"], i["ask_type"])).fetchone():
                continue  # a later ticket's decided items are kept as they are
            conn.execute("insert into chase_item (tenant_id, period, supplier_gstin, supplier_name, ask_type, invoices, at_stake, risk, reasons, flags, feed_state, simulated)"
                         " values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,true)", (user.tenant_id, period, i["supplier_gstin"], i["supplier_name"], i["ask_type"], Jsonb(i["invoices"]), i["at_stake"], i["risk"], Jsonb(i["reasons"]), Jsonb(i["flags"]), i["feed_state"]))
        audit(conn, user, "chase.build", "month", month_id, None, {"items": len(items)})
    return {"items": len(items)}


def _list(conn, tenant_id: int, period: str):
    return conn.execute("select id, supplier_gstin, supplier_name, ask_type, invoices, at_stake::text as at_stake, risk::float as risk, reasons, flags, feed_state, state, simulated"
                        " from chase_item where tenant_id = %s and period = %s order by risk * at_stake desc, id", (tenant_id, period)).fetchall()


@router.get("/api/months/{month_id}/chase")
def get(month_id: int, user: User = Depends(current_user)):
    with connect() as conn:
        period = _month(conn, user, month_id)
        items = _list(conn, user.tenant_id, period)
        day = _day(conn, user.tenant_id)
    return {"period": period, "banner": BANNER, "never": NEVER, "early_alert_day": day, "items": items,
            "state": "Unverified lead" if any(i["feed_state"] != "no feed" for i in items) else "Could not check"}


@router.get("/api/months/{month_id}/chase.csv")
def export(month_id: int, user: User = Depends(current_user)):
    with connect() as conn:
        period = _month(conn, user, month_id)
        items = _list(conn, user.tenant_id, period)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    buf.write(f"# {BANNER}\n")
    w.writerow(["supplier_gstin", "supplier_name", "ask_type", "invoices", "itc_at_stake", "risk", "feed_state", "simulated_feed"])
    for i in items:
        w.writerow([i["supplier_gstin"], i["supplier_name"], i["ask_type"], ";".join(x["invoice_no"] for x in i["invoices"]), i["at_stake"], f"{i['risk']:.2f}", i["feed_state"], "yes"])
    return Response(buf.getvalue(), media_type="text/csv", headers={"content-disposition": f'attachment; filename="chase-{period}-SIMULATED.csv"'})


@router.get("/api/chase/eval")
def eval_(user: User = Depends(current_user)):
    return evalset.run()
