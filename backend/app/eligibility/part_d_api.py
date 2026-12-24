import hashlib
import json
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..audit import audit, month_changed
from ..auth import User, current_user, require
from ..db import connect
from ..rules.table import lookup
from . import mixed, scope
from .pay_api import _end, _month

router = APIRouter()
NOTE = ("Working paper, not a return. Ratios come from inputs your company entered; rule values count only once they are a standard rule or a CA has verified them. "
        "Lines that depend on an unverified rule are in the CA's verification queue.")
RULES = ("capital_goods_months", "tax_split_by_state", "isd_common_services_from")


class Scope(BaseModel):
    registration: str = Field(pattern="^(regular|composition|unregistered)$")


@router.put("/api/scope")
def put_scope(body: Scope, user: User = Depends(require("approver", "ca"))):
    with connect() as conn:
        before = conn.execute("select registration from tenant where id = %s", (user.tenant_id,)).fetchone()["registration"]
        conn.execute("update tenant set registration = %s where id = %s", (body.registration, user.tenant_id))
        audit(conn, user, "scope.set", "tenant", user.tenant_id, {"registration": before}, {"registration": body.registration})
    return body


class Ledgers(BaseModel):
    ledgers: dict[str, str]  # ledger -> input | capital


@router.put("/api/mixed-use/ledgers")
def put_ledgers(body: Ledgers, user: User = Depends(require("approver", "ca"))):
    if any(k not in ("input", "capital") for k in body.ledgers.values()) or any(not k.strip() for k in body.ledgers):
        raise HTTPException(422, "Each ledger needs a name and a kind of input or capital")
    with connect() as conn:
        conn.execute("delete from common_ledger where tenant_id = %s", (user.tenant_id,))
        for led, kind in body.ledgers.items():
            conn.execute("insert into common_ledger (tenant_id, ledger, kind) values (%s,%s,%s)", (user.tenant_id, led.strip(), kind))
        audit(conn, user, "mixed_use.ledgers", "tenant", user.tenant_id, None, body.ledgers)
    return body


class Inputs(BaseModel):
    period: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    exempt_turnover: Decimal = Field(ge=0)
    total_turnover: Decimal = Field(gt=0)
    non_business_percent: Decimal = Field(default=Decimal(0), ge=0, le=100)


@router.put("/api/mixed-use/inputs")
def put_inputs(body: Inputs, user: User = Depends(require("executive", "approver", "ca"))):
    if body.exempt_turnover > body.total_turnover:
        raise HTTPException(422, "Exempt turnover cannot exceed total turnover")
    with connect() as conn:
        before = conn.execute("select exempt_turnover::text, total_turnover::text, non_business_percent::text from mixed_use_input where tenant_id = %s and period = %s", (user.tenant_id, body.period)).fetchone()
        conn.execute("insert into mixed_use_input (tenant_id, period, exempt_turnover, total_turnover, non_business_percent, set_by) values (%s,%s,%s,%s,%s,%s)"
                     " on conflict (tenant_id, period) do update set exempt_turnover = excluded.exempt_turnover, total_turnover = excluded.total_turnover, non_business_percent = excluded.non_business_percent, set_by = excluded.set_by",
                     (user.tenant_id, body.period, body.exempt_turnover, body.total_turnover, body.non_business_percent, user.id))
        month_changed(conn, user, body.period)
        audit(conn, user, "mixed_use.inputs", "mixed_use_input", body.period, before, body.model_dump(mode="json"))
    return {"period": body.period}


def build(conn, tenant_id: int, period: str) -> dict:
    scope.require_regular(conn, tenant_id)
    end = _end(period)
    rules = {k: lookup(conn, k, end, tenant_id) for k in RULES}
    inp = conn.execute("select exempt_turnover, total_turnover, non_business_percent from mixed_use_input where tenant_id = %s and period = %s", (tenant_id, period)).fetchone()
    t = conn.execute("select gstin from tenant where id = %s", (tenant_id,)).fetchone()
    own = (t["gstin"] or "")
    notes, queue = [], sorted(k for k, r in rules.items() if r.state == "Needs CA")
    ledgers = {r["ledger"]: r["kind"] for r in conn.execute("select ledger, kind from common_ledger where tenant_id = %s", (tenant_id,)).fetchall()}
    books = conn.execute("select id, period, invoice_no, supplier_name, supplier_gstin, recipient_gstin, ledger, igst, cgst, sgst, igst + cgst + sgst as tax from book_record where tenant_id = %s and period <= %s and doc_type <> 'credit_note' order by id", (tenant_id, period)).fetchall()
    mixed_lines = []
    if not inp:
        notes.append("No exempt and total turnover has been entered for this month, so no mixed-use reversal is computed.")
    elif ledgers:
        m = mixed.months_ok(rules["capital_goods_months"].value) if rules["capital_goods_months"].usable else None
        common = sum((b["tax"] for b in books if b["period"] == period and ledgers.get(b["ledger"]) == "input"), Decimal(0))
        rev = mixed.input_reversal(common, inp["exempt_turnover"], inp["total_turnover"])
        mixed_lines.append({"what": "Common inputs and input services", "basis": f"credit {common:.2f} x exempt {inp['exempt_turnover']} / total {inp['total_turnover']}", "amount": f"{rev:.2f}", "state": "Working paper"})
        if m is None:
            notes.append(f"The capital goods spread is {rules['capital_goods_months'].state}, so the capital goods reversal is not computed.")
        else:
            for b in books:
                if ledgers.get(b["ledger"]) == "capital" and 0 <= mixed.months_between(b["period"], period) < m:
                    r = mixed.capital_month_reversal(b["tax"], m, inp["exempt_turnover"], inp["total_turnover"])
                    mixed_lines.append({"what": f"Capital goods {b['invoice_no']}", "basis": f"credit {b['tax']:.2f} / {m} months x exempt ratio", "amount": f"{r:.2f}", "state": rules["capital_goods_months"].state})
        if inp["non_business_percent"] > 0:
            mixed_lines.append({"what": "Non-business use of common credit", "basis": f"credit {common:.2f} x {inp['non_business_percent']}%", "amount": f"{mixed.q(common * inp['non_business_percent'] / 100):.2f}", "state": "Working paper"})
    else:
        notes.append("No ledger has been marked as common (used for both taxable and exempt supplies), so no mixed-use reversal is computed.")
    split_rule = rules["tax_split_by_state"]
    split_on = split_rule.usable and mixed.split_ok(split_rule.value)
    if not split_on:
        notes.append(f"The tax split by state is {split_rule.state}, so IGST against CGST and SGST is not checked.")
    splits, no_gstin, branches = [], [], {}
    for b in books:
        if b["period"] != period:
            continue
        rec = b["recipient_gstin"]
        if rec == "":
            no_gstin.append({"book_id": b["id"], "invoice_no": b["invoice_no"], "supplier_name": b["supplier_name"], "tax": f"{b['tax']:.2f}",
                             "action": "No buyer GSTIN on the invoice, so no credit. Fix the account's GSTIN with the seller (for example the e-commerce account) and ask for a new invoice."})
            continue
        if rec and own and rec != own:
            br = branches.setdefault(rec, {"recipient_gstin": rec, "state": mixed.state_of(rec), "invoices": 0, "tax": Decimal(0)})
            br["invoices"] += 1
            br["tax"] += b["tax"]
        if split_on:
            p = mixed.split_problem(mixed.state_of(rec or own), mixed.state_of(b["supplier_gstin"]), b["igst"], b["cgst"], b["sgst"])
            if p:
                splits.append({"book_id": b["id"], "invoice_no": b["invoice_no"], "supplier_name": b["supplier_name"], "problem": p, "tax": f"{b['tax']:.2f}"})
    isd = rules["isd_common_services_from"]
    out = {"period": period, "note": NOTE, "notes": notes, "queue": queue, "inputs": {k: str(v) for k, v in inp.items()} if inp else None,
           "rules": {k: {"state": r.state, "reason": r.reason} for k, r in rules.items()},
           "mixed_use": mixed_lines, "mixed_use_total": f"{sum((Decimal(l['amount']) for l in mixed_lines), Decimal(0)):.2f}",
           "state_split": splits, "no_buyer_gstin": no_gstin,
           "branches": [{**v, "tax": f"{v['tax']:.2f}", "isd_note": f"Common services go through an input service distributor from the date in the rule table ({isd.state})."} for v in branches.values()]}
    return out


def _digest(w: dict) -> str:
    keep = {k: w[k] for k in ("mixed_use", "state_split", "no_buyer_gstin", "branches", "rules")}
    return hashlib.sha256(json.dumps(keep, sort_keys=True, default=str).encode()).hexdigest()


@router.get("/api/months/{month_id}/eligibility-d")
def get(month_id: int, user: User = Depends(current_user)):
    with connect() as conn:
        w = build(conn, user.tenant_id, _month(conn, user, month_id))
        so = conn.execute("select s.signed_at, u.email, s.snapshot from worksheet_signoff s join app_user u on u.id = s.signed_by where s.tenant_id = %s and s.period = %s and s.kind = 'eligibility_d'", (user.tenant_id, w["period"])).fetchone()
    w["signoff"] = {"by": so["email"], "at": so["signed_at"].isoformat(), "changed_since": so["snapshot"]["digest"] != _digest(w), "had_needs_ca": so["snapshot"]["queue"]} if so else None
    return w


@router.post("/api/months/{month_id}/eligibility-d/sign")
def sign(month_id: int, user: User = Depends(require("approver"))):
    """Signing records what the Approver saw, including which rules were still Needs CA; it does not make them verified."""
    with connect() as conn:
        w = build(conn, user.tenant_id, _month(conn, user, month_id))
        snap = {"digest": _digest(w), "queue": w["queue"], "mixed_use_total": w["mixed_use_total"]}
        conn.execute("insert into worksheet_signoff (tenant_id, period, kind, signed_by, snapshot) values (%s,%s,'eligibility_d',%s,%s)"
                     " on conflict (tenant_id, period, kind) do update set signed_by = excluded.signed_by, signed_at = now(), snapshot = excluded.snapshot", (user.tenant_id, w["period"], user.id, Jsonb(snap)))
        audit(conn, user, "eligibility_d.sign", "month", month_id, None, snap)
    return snap
