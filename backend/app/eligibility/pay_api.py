import calendar
import os
import random
import re
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from ..audit import audit, month_changed
from ..auth import User, current_user, require
from ..db import connect
from ..intake.normalise import date_order, parse_money, read_date
from ..intake.read import Unreadable, read
from ..leakage.ageing import EDGES
from ..rules.table import lookup
from . import payments as pay

router = APIRouter()
WHO = ("executive", "approver", "ca")
NOTE = ("Working paper, not a return. Dates come from the rule table and only count once they are a standard rule or a CA has verified them. "
        "Bank lines count only after a person links them. Every line says where its payment came from.")


def _end(period: str) -> date:
    y, m = int(period[:4]), int(period[5:7])
    return date(y, m, calendar.monthrange(y, m)[1])


def _bad_period(p: str) -> bool:
    return not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", p)


def _month(conn, user: User, month_id: int) -> str:
    row = conn.execute("select period from month where id = %s and tenant_id = %s", (month_id, user.tenant_id)).fetchone()
    if not row:
        raise HTTPException(404, "No such month")
    return row["period"]


def _demo_month(conn, user: User, month_id: int) -> str:
    """Made-up rows go only into an unsigned month of a demo install."""
    if os.environ.get("SEED_DEMO") != "1":
        raise HTTPException(404, "Made-up data is only available on a demo install")
    row = conn.execute("select period, status from month where id = %s and tenant_id = %s for update", (month_id, user.tenant_id)).fetchone()
    if not row:
        raise HTTPException(404, "No such month")
    if row["status"] == "approved":
        raise HTTPException(409, "This month is already signed off. Reopen it before adding or changing its bills")
    return row["period"]


def _invoice_key(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def worksheet(conn, tenant_id: int, period: str) -> dict:
    end, start = _end(period), date(int(period[:4]), int(period[5:7]), 1)
    r37, r37a = lookup(conn, "rule_37_days", end, tenant_id), lookup(conn, "rule_37a_cutoff", end, tenant_id)
    days = pay.days_ok(r37.value) if r37.usable else None
    cut = r37a.value if r37a.usable and pay.cutoff_ok(r37a.value) else None
    invs = {r["id"]: (pay.Inv(r["id"], r["invoice_no"], r["supplier_gstin"], r["invoice_date"], r["total"], r["igst"] + r["cgst"] + r["sgst"]), r["supplier_name"])
            for r in conn.execute("select id, invoice_no, supplier_gstin, supplier_name, invoice_date, total, igst, cgst, sgst from book_record where tenant_id = %s and doc_type <> 'credit_note' and invoice_date <= %s order by id", (tenant_id, end)).fetchall()}
    pays: dict = {}
    n_pay = 0
    for p in conn.execute("select book_id, paid_on, amount, source from payment where tenant_id = %s and paid_on <= %s", (tenant_id, end)).fetchall():
        pays.setdefault(p["book_id"], []).append(pay.Pay(p["paid_on"], p["amount"], p["source"]))
        n_pay += 1
    loaded = conn.execute("select 1 from payment where tenant_id = %s limit 1", (tenant_id,)).fetchone() is not None
    sup = {r["supplier_gstin"]: r["paid_on"] for r in conn.execute("select supplier_gstin, paid_on from supplier_tax_status where tenant_id = %s", (tenant_id,)).fetchall()}
    lines, notes = [], []
    if not loaded:
        notes.append("No payment has been loaded for this company, so every invoice would look unpaid. No reversal is computed until payments are loaded.")
    if loaded and days is None:
        notes.append(f"The payment-period rule is {r37.state}, so no reversal date can be computed. The ageing below is fact, not law.")
    if cut is None:
        notes.append(f"The supplier-unpaid rule is {r37a.state}, so no reversal under it can be computed.")
    for bid, (inv, name) in invs.items():
        got = []
        if loaded and days:
            got += pay.rule_37_lines(inv, pays.get(bid, []), days, end)
        if cut and inv.supplier_gstin in sup:
            got += pay.rule_37a_lines(inv, sup[inv.supplier_gstin], cut, end)
        both = len({g["rule"] for g in got if g["kind"] == "reverse"}) > 1
        for g in got:
            if start <= g["date"] <= end:
                lines.append({"book_id": bid, "invoice_no": inv.invoice_no, "supplier_name": name, "kind": g["kind"], "rule": g["rule"], "date": g["date"].isoformat(), "due": g["due"].isoformat(),
                              "amount": f"{g['amount']:.2f}", "payment_source": g["source"], "state": (r37 if g["rule"] == "rule_37_days" else r37a).state,
                              "overlap": both and "Reversed under both rules; a CA decides whether both apply" or None})
    buckets = []
    ages = [((end - i.invoice_date).days, pay.unpaid_share(i, pays.get(b, []), end)) for b, (i, _) in invs.items() if loaded]
    for lo, hi, label in EDGES:
        mine = [u for a, u in ages if a >= lo and (hi is None or a <= hi) and u > 0]
        buckets.append({"label": label, "count": len(mine), "unpaid": f"{sum(mine, Decimal(0)):.2f}"})
    tot = lambda kind: f"{sum((Decimal(l['amount']) for l in lines if l['kind'] == kind), Decimal(0)):.2f}"
    return {"period": period, "note": NOTE, "notes": notes, "payments_loaded": loaded, "payment_rows": n_pay,
            "rules": {"rule_37_days": {"state": r37.state, "reason": r37.reason, "days": days}, "rule_37a_cutoff": {"state": r37a.state, "reason": r37a.reason, "value": cut}},
            "lines": lines, "totals": {"reverse": tot("reverse"), "reclaim": tot("reclaim")}, "ageing": buckets}


@router.get("/api/months/{month_id}/payment-worksheet")
def get_worksheet(month_id: int, for_period: str | None = Query(None), user: User = Depends(current_user)):
    with connect() as conn:
        base = _month(conn, user, month_id)
        period = for_period or base
        if _bad_period(period) or period < base:
            raise HTTPException(422, "for_period must be a month (YYYY-MM) no earlier than this one")
        return worksheet(conn, user.tenant_id, period)


class Payment(BaseModel):
    invoice_no: str
    supplier_gstin: str | None = None
    paid_on: date
    amount: Decimal
    mode: str | None = None


class Payments(BaseModel):
    payments: list[Payment]


@router.post("/api/payments")
def add_payments(body: Payments, user: User = Depends(require(*WHO))):
    added, already, unmatched = 0, 0, []
    with connect() as conn:
        books = conn.execute("select id, invoice_no, supplier_gstin, period from book_record where tenant_id = %s and doc_type <> 'credit_note'", (user.tenant_id,)).fetchall()
        there = {(r["book_id"], r["paid_on"], r["amount"]) for r in conn.execute("select book_id, paid_on, amount from payment where tenant_id = %s and source = 'ledger'", (user.tenant_id,)).fetchall()}
        by_no: dict = {}
        for b in books:
            by_no.setdefault(_invoice_key(b["invoice_no"]), []).append(b)
        for p in body.payments:
            hits = [b for b in by_no.get(_invoice_key(p.invoice_no), []) if not p.supplier_gstin or b["supplier_gstin"] == p.supplier_gstin]
            if p.amount <= 0 or len(hits) != 1:
                unmatched.append({"invoice_no": p.invoice_no, "why": "amount must be above zero" if p.amount <= 0 else "no such invoice" if not hits else "more than one invoice has this number; add the supplier GSTIN"})
                continue
            if (hits[0]["id"], p.paid_on, p.amount) in there:
                already += 1
                continue
            conn.execute("insert into payment (tenant_id, book_id, paid_on, amount, mode, source) values (%s,%s,%s,%s,%s,'ledger')", (user.tenant_id, hits[0]["id"], p.paid_on, p.amount, p.mode))
            month_changed(conn, user, hits[0]["period"])
            added += 1
        audit(conn, user, "payments.add", "payment", "batch", None, {"added": added, "unmatched": len(unmatched)})
    return {"added": added, "already": already, "unmatched": unmatched}


HEADINGS = {"invoice_no": r"(invoice|inv|bill|ref).*(no|num)", "supplier_gstin": r"gstin", "paid_on": r"date", "amount": r"amount|paid|debit"}


class PaymentFile(BaseModel):
    name: str
    text: str | None = None
    base64: str | None = None


@router.post("/api/payments/file")
def load_payments(body: PaymentFile, user: User = Depends(require(*WHO))):
    """A list of payments with bill number, payment date and amount. The same payment loaded twice is counted once."""
    try:
        _, heads, rows = read(body.name, body.text, body.base64)
    except Unreadable as e:
        raise HTTPException(422, str(e))
    col: dict = {}
    for f, pat in HEADINGS.items():
        # "Payment date" beats "Invoice date" when a file has both
        fits = sorted((h for h in heads if re.search(pat, h.lower()) and h not in col.values()), key=lambda h: not re.search(r"pa(id|yment)", h.lower()))
        if fits:
            col[f] = fits[0]
    missing = [n for f, n in (("invoice_no", "bill number"), ("paid_on", "payment date"), ("amount", "amount paid")) if f not in col]
    if missing:
        raise HTTPException(422, f"The file has no column for: {', '.join(missing)}. Name the columns Bill no, Supplier GSTIN, Payment date and Amount paid")
    good, bad = [], []
    order, now = date_order([r[col["paid_on"]] for r in rows]), f"{date.today():%Y-%m}"
    for r in rows:
        (day, other), amount = read_date(r[col["paid_on"]], order, now), parse_money(r[col["amount"]])
        if other:
            bad.append({"invoice_no": r[col["invoice_no"]], "why": f"the date {r[col['paid_on']]} could be {day} or {other}; write it as year-month-day"})
        elif day is None or amount is None:
            bad.append({"invoice_no": r[col["invoice_no"]], "why": "the date or amount could not be read"})
        else:
            good.append(Payment(invoice_no=r[col["invoice_no"]], supplier_gstin=(r[col["supplier_gstin"]].strip().upper() or None) if "supplier_gstin" in col else None, paid_on=day, amount=amount))
    out = add_payments(Payments(payments=good), user)
    return {**out, "unmatched": bad + out["unmatched"]}


class Line(BaseModel):
    line_date: date
    amount: Decimal
    narration: str = ""


class Lines(BaseModel):
    lines: list[Line]


@router.post("/api/bank-lines")
def add_bank_lines(body: Lines, user: User = Depends(require(*WHO))):
    """Each line gets at most one suggested invoice, by amount and by the invoice number in the narration. A suggestion is an Unverified lead and is never counted as payment."""
    with connect() as conn:
        books = conn.execute("select id, invoice_no, total from book_record where tenant_id = %s and doc_type <> 'credit_note'", (user.tenant_id,)).fetchall()
        for ln in body.lines:
            same = [b for b in books if b["total"] == ln.amount]
            named = [b for b in same if _invoice_key(b["invoice_no"]) and _invoice_key(b["invoice_no"]) in _invoice_key(ln.narration)]
            pick = named[0] if len(named) == 1 else same[0] if len(same) == 1 and not named else None
            conn.execute("insert into bank_line (tenant_id, line_date, amount, narration, suggested_book_id) values (%s,%s,%s,%s,%s)", (user.tenant_id, ln.line_date, ln.amount, ln.narration[:300], pick["id"] if pick else None))
        audit(conn, user, "bank_lines.add", "bank_line", "batch", None, {"lines": len(body.lines)})
    return {"added": len(body.lines)}


@router.get("/api/bank-lines")
def bank_lines(user: User = Depends(current_user)):
    with connect() as conn:
        rows = conn.execute(
            "select l.id, l.line_date::text as line_date, l.amount::text as amount, l.narration, l.state, l.suggested_book_id, s.invoice_no as suggested_invoice, l.linked_book_id, u.email as linked_by"
            " from bank_line l left join book_record s on s.id = l.suggested_book_id left join app_user u on u.id = l.linked_by where l.tenant_id = %s order by l.id", (user.tenant_id,)).fetchall()
    return rows


class Link(BaseModel):
    book_id: int


@router.post("/api/bank-lines/{line_id}/link")
def link(line_id: int, body: Link, user: User = Depends(require(*WHO))):
    """The only way a bank line becomes a payment."""
    with connect() as conn:
        ln = conn.execute("select * from bank_line where id = %s and tenant_id = %s for update", (line_id, user.tenant_id)).fetchone()
        if not ln:
            raise HTTPException(404, "No such bank line")
        if ln["state"] == "Linked":
            raise HTTPException(409, "Already linked")
        bill = conn.execute("select period from book_record where id = %s and tenant_id = %s", (body.book_id, user.tenant_id)).fetchone()
        if not bill:
            raise HTTPException(404, "No such invoice")
        month_changed(conn, user, bill["period"])
        pid = conn.execute("insert into payment (tenant_id, book_id, paid_on, amount, mode, source, linked_by, bank_line_id) values (%s,%s,%s,%s,'bank','bank_line',%s,%s) returning id",
                           (user.tenant_id, body.book_id, ln["line_date"], ln["amount"], user.id, line_id)).fetchone()["id"]
        conn.execute("update bank_line set state = 'Linked', linked_book_id = %s, linked_by = %s, linked_at = now() where id = %s", (body.book_id, user.id, line_id))
        audit(conn, user, "bank_line.link", "bank_line", line_id, {"state": "Unverified lead", "suggested": ln["suggested_book_id"]}, {"state": "Linked", "book_id": body.book_id, "payment_id": pid})
    return {"payment_id": pid}


class SupplierStatus(BaseModel):
    supplier_gstin: str
    paid_on: date | None = None
    note: str | None = None


@router.put("/api/supplier-tax-status")
def put_status(body: SupplierStatus, user: User = Depends(require(*WHO))):
    with connect() as conn:
        if not conn.execute("select 1 from book_record where tenant_id = %s and supplier_gstin = %s limit 1", (user.tenant_id, body.supplier_gstin)).fetchone():
            raise HTTPException(404, "No invoice from this supplier")
        before = conn.execute("select paid_on from supplier_tax_status where tenant_id = %s and supplier_gstin = %s", (user.tenant_id, body.supplier_gstin)).fetchone()
        conn.execute("insert into supplier_tax_status (tenant_id, supplier_gstin, paid_on, note, set_by) values (%s,%s,%s,%s,%s)"
                     " on conflict (tenant_id, supplier_gstin) do update set paid_on = excluded.paid_on, note = excluded.note, set_by = excluded.set_by, set_at = now()",
                     (user.tenant_id, body.supplier_gstin, body.paid_on, body.note, user.id))
        audit(conn, user, "supplier_tax_status.set", "supplier_tax_status", body.supplier_gstin, {"paid_on": str(before["paid_on"]) if before and before["paid_on"] else None}, {"paid_on": str(body.paid_on) if body.paid_on else None, "note": body.note})
    return {"supplier_gstin": body.supplier_gstin}


@router.post("/api/months/{month_id}/payments/synthetic")
def synthetic(month_id: int, user: User = Depends(require("approver", "ca"))):
    """Invents a payment ledger for this month's invoices so the screens have something to show. Marked synthetic; replaces earlier synthetic payments."""
    with connect() as conn:
        period = _demo_month(conn, user, month_id)
        rng = random.Random(f"{user.tenant_id}:{period}")
        conn.execute("delete from payment where tenant_id = %s and source = 'synthetic'", (user.tenant_id,))
        n = 0
        for b in conn.execute("select id, invoice_date, total from book_record where tenant_id = %s and period = %s order by id", (user.tenant_id, period)).fetchall():
            roll = rng.random()
            if roll < .10:
                continue
            parts = [(rng.randint(5, 60), Decimal(1))] if roll < .75 else [(rng.randint(5, 60), Decimal("0.5")), (rng.randint(90, 260), Decimal("0.5"))]
            for k, (delay, share) in enumerate(parts):
                amt = (b["total"] * share).quantize(Decimal("0.01")) if k < len(parts) - 1 else b["total"] - sum(((b["total"] * s).quantize(Decimal("0.01")) for _, s in parts[:-1]), Decimal(0))
                conn.execute("insert into payment (tenant_id, book_id, paid_on, amount, mode, source) values (%s,%s,%s,%s,'bank','synthetic')", (user.tenant_id, b["id"], b["invoice_date"] + timedelta(days=delay), amt))
                n += 1
        audit(conn, user, "payments.synthetic", "month", month_id, None, {"rows": n})
    return {"rows": n}
