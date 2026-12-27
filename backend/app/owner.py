"""The month in rupees for a business owner: what is safe to claim, what is stuck and why, what needs an answer, and what needs a CA.

Every rupee of tax in the month's books lands in exactly one bucket. The safe figure is what is left after everything doubtful is taken out:
nothing reaches it on a model's word, and nothing that depends on an expert's judgement is in it.
"""
import calendar
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .audit import audit
from .auth import User, current_user, require
from .db import connect
from .eligibility import classify, scope
from .eligibility.answers import answers, supplier_key
from .eligibility.categories import CATEGORIES, norm_ledger
from .leakage import ageing, guard
from .policy import check as policy
from .rules.table import lookup

router = APIRouter()
KINDS = ("business", *(k for k in CATEGORIES if k != "NONE"), "PERSONAL", "ask_ca")
HEADS = ("igst", "cgst", "sgst")  # each is claimed on its own line of the return, and one kind of tax never stands in for another
BUCKETS = ("claim", "answer", "ask_ca", "blocked", "too_late", "missing", "confirm_pair", "differs", "other_month", "not_available", "twice", "rounding", "carried", "given_up")
WHY = {"only_in_books": "missing", "mismatched": "differs", "mismatch_in_period": "other_month", "reconciled": "not_available", "duplicate": "twice"}


def _month(conn, user: User, month_id: int) -> dict:
    row = conn.execute("select id, period, status from month where id = %s and tenant_id = %s", (month_id, user.tenant_id)).fetchone()
    if not row:
        raise HTTPException(404, "No such month")
    return row


def _late_or_early(conn, tenant_id: int, period: str) -> list[dict]:
    """Bills whose two sides fall in different months. The credit can be taken in the later of the two, once both exist."""
    return conn.execute(
        "select b.id, b.period as book_period, p.period as portal_period, least(b.igst, p.igst) as igst, least(b.cgst, p.cgst) as cgst, least(b.sgst, p.sgst) as sgst from match_status s"
        " join book_record b on s.side = 'book' and b.id = s.record_id join portal_record p on p.id = s.partner_id"
        " where s.tenant_id = %s and s.status = 'mismatch_in_period' and p.itc_available = 'Y' and p.doc_type <> 'credit_note' and greatest(b.period, p.period) = %s", (tenant_id, period)).fetchall()


def summary(conn, tenant_id: int, period: str, approved: bool = False, today: date | None = None, most: int | None = 200) -> dict:
    y, m = int(period[:4]), int(period[5:7])
    month_end = date(y, m, calendar.monthrange(y, m)[1])
    # A return is filed after its month ends, so that is the earliest day this credit can be claimed.
    claim_day = month_end + timedelta(days=1)
    if not approved:
        claim_day = max(claim_day, today or date.today())
    by_head = {h: guard.load(conn, tenant_id, period, h) for h in HEADS}
    items = by_head["igst"][0]
    claimed_of, supported_of = {i.book_id: Decimal(0) for i in items}, {i.book_id: {} for i in items}
    for h, (rows, _) in by_head.items():
        for i in rows:
            claimed_of[i.book_id] += i.claimed
            supported_of[i.book_id][h] = min(i.supported, i.claimed)
    crossed = {r["id"]: r for r in _late_or_early(conn, tenant_id, period)}
    ids = [i.book_id for i in items] + list(crossed)
    book = {r["id"]: r for r in conn.execute(
        "select id, supplier_name, supplier_gstin, invoice_no, invoice_date, ledger, coalesce(narration, '') as narration, igst + cgst + sgst as tax from book_record where id = any(%s)", (ids,)).fetchall()}
    rcm = {r["book_id"] for r in conn.execute("select book_id from rcm_result where book_id = any(%s)", (ids,)).fetchall()}
    pairs = {r["book_id"] for r in conn.execute("select book_id from match_proposal where tenant_id = %s and state = 'pending'", (tenant_id,)).fetchall()}
    said = answers(conn, tenant_id)
    _, own = policy.current(conn, tenant_id)
    by_ledger = {norm_ledger(k): "business" if v == "NONE" else v for k, v in (own.get("ledger_category_map") or {}).items() if v == "NONE" or v in KINDS}  # the company's policy, then what people confirmed
    by_ledger |= {r["ledger_key"]: ("business" if r["category"] == "NONE" else r["category"]) for r in conn.execute("select ledger_key, category from expense_category_map where tenant_id = %s", (tenant_id,)).fetchall()}
    settled = {r["record_id"]: r["resolution"] for r in conn.execute("select record_id, resolution from bill_state where tenant_id = %s and side = 'book' and settled and resolution is not null", (tenant_id,)).fetchall()}
    # "not claiming" holds even if the supplier reports the bill later
    given_up = {r["record_id"] for r in conn.execute("select record_id from work_item where tenant_id = %s and side = 'book' and resolution = 'not_claiming'", (tenant_id,)).fetchall()}
    exempt = conn.execute("select sells_exempt from tenant where id = %s", (tenant_id,)).fetchone()["sells_exempt"]
    blocked_rule, last_date = lookup(conn, "blocked_credit_list_17_5", month_end, tenant_id), lookup(conn, "section_16_4_deadline", claim_day, tenant_id)
    listed = blocked_rule.value.get("categories") if blocked_rule.usable and isinstance(blocked_rule.value, dict) else None
    dated = last_date.usable and ageing._usable(last_date.value)

    total = dict.fromkeys(BUCKETS, Decimal(0))
    heads, blocked_2b, back = dict.fromkeys(HEADS, Decimal(0)), dict.fromkeys(HEADS, Decimal(0)), dict.fromkeys(HEADS, Decimal(0))
    lists: dict = {b: [] for b in BUCKETS}
    to_ask: dict = {}

    def put(bucket: str, b: dict, amount: Decimal, **more):
        if amount > 0:
            total[bucket] += amount
            due = ageing.deadline_for(b["invoice_date"], policy.own_last_day(own, last_date.value)).isoformat() if dated else None
            lists[bucket].append({"book_id": b["id"], "invoice_no": b["invoice_no"], "supplier_name": b["supplier_name"], "supplier_gstin": b["supplier_gstin"],
                                  "invoice_date": b["invoice_date"].isoformat(), "amount": f"{amount:.2f}", "claim_by": due, **more})

    def place(b: dict, claimed: Decimal, by: dict, why: str):
        supported = sum(by.values(), Decimal(0))
        key = supplier_key(b["supplier_gstin"], b["supplier_name"])
        ans = said.get(key) or (by_ledger.get(norm_ledger(b["ledger"])) if b["ledger"].strip() else None)
        if ans in KINDS and ans not in ("business", "ask_ca"):
            if listed is None:
                ans = "ask_ca"  # no usable list to hold the answer against
            elif ans in listed:
                for h in HEADS:
                    blocked_2b[h] += by.get(h, Decimal(0))
                return put("blocked", b, claimed, kind=ans)
        if b["id"] in rcm:  # an import, or tax the buyer pays: neither is settled by the supplier's return
            return put("ask_ca", b, claimed, kind="rcm")
        if b["id"] in given_up:
            return put("given_up", b, claimed)
        rest = settled.get(b["id"])
        put({"carry": "carried", "accept": "given_up"}.get(rest, "rounding" if why == "not_available" and supported > 0 else why), b, claimed - supported)
        if supported <= 0:
            return
        if not dated:
            return put("ask_ca", b, supported, kind="deadline")
        if ageing.deadline_for(b["invoice_date"], last_date.value) < claim_day:
            return put("too_late", b, supported)
        if ans == "ask_ca":
            return put("ask_ca", b, supported, kind="unsure")
        if ans is None:
            q = to_ask.setdefault(key, {"supplier_key": key, "supplier_name": b["supplier_name"], "amount": Decimal(0), "bills": 0, "what": "", "top": Decimal(0)})
            q["amount"] += supported
            q["bills"] += 1
            if supported > q["top"] and (b["ledger"] + b["narration"]).strip():
                q["top"], q["what"], q["ledger"], q["narration"] = supported, " · ".join(x for x in (b["ledger"].strip(), b["narration"].strip()) if x), b["ledger"], b["narration"]
            return put("answer", b, supported)
        if exempt is None:
            return put("answer", b, supported)
        if exempt:
            return put("ask_ca", b, supported, kind="mixed")
        put("claim", b, supported)
        for h in HEADS:
            heads[h] += by[h]
            if crossed.get(b["id"], {}).get("portal_period", period) < period:
                back[h] += by[h]  # reported in an earlier month's GSTR-2B, claimed now

    here = set()
    for i in items:
        here.add(i.book_id)
        why = "confirm_pair" if i.book_id in pairs and i.status == "only_in_books" else WHY[i.status]
        c = crossed.get(i.book_id)
        place(book[i.book_id], claimed_of[i.book_id], {h: c[h] for h in HEADS} if c else supported_of[i.book_id], why)
    earlier = Decimal(0)
    for bid, c in crossed.items():
        if bid not in here and bid not in given_up:  # a bill from an earlier month that only now reached the portal
            before = total["claim"]
            by = {h: c[h] for h in HEADS}
            place(book[bid], sum(by.values(), Decimal(0)), by, "other_month")
            earlier += total["claim"] - before

    notes = guard.credit_notes(conn, tenant_id, period)
    off = {h: sum((n[h] for n in notes), Decimal(0)) for h in HEADS}
    safe = {h: max(heads[h] - off[h], Decimal(0)) for h in HEADS}
    noted = sum(off.values(), Decimal(0))
    in_2b = conn.execute("select itc_available = 'Y' as y, " + ", ".join(f"coalesce(sum(case when doc_type = 'credit_note' then -{h} else {h} end), 0) as {h}" for h in HEADS) + " from portal_record where tenant_id = %s and period = %s and (itc_available = 'Y' or doc_type <> 'credit_note') group by 1", (tenant_id, period)).fetchall()
    got = {r["y"]: r for r in in_2b}
    no = dict.fromkeys(HEADS, Decimal(0))
    a5 = {h: got.get(True, no)[h] + back[h] for h in HEADS}
    # Table 4 of GSTR-3B, by CBIC circular 170/02/2022, paragraph 4.3
    table4 = {"4A5": a5, "4B1": blocked_2b, "4B2": {h: a5[h] - blocked_2b[h] - safe[h] for h in HEADS}, "4C": safe, "4D1": back, "4D2": got.get(False, no)}
    portal = conn.execute("select count(*)::int as n from portal_record where tenant_id = %s and period = %s", (tenant_id, period)).fetchone()["n"]
    extra = conn.execute(
        "select p.supplier_name, p.supplier_gstin, p.invoice_no, p.invoice_date, (p.igst + p.cgst + p.sgst)::text as amount, sum(p.igst + p.cgst + p.sgst) over () as whole, count(*) over ()::int as n from portal_record p join bill_state s on s.side = 'portal' and s.record_id = p.id"
        " where p.tenant_id = %s and p.period = %s and s.status = 'only_on_portal' and not s.duplicate and not s.settled and p.doc_type <> 'credit_note'"
        " and not exists (select 1 from match_proposal m where m.portal_id = p.id and m.state = 'pending') order by p.igst + p.cgst + p.sgst desc, p.id limit 200", (tenant_id, period)).fetchall()
    loaded = conn.execute("select count(*)::int as n, coalesce(sum(igst + cgst + sgst), 0) as t from book_record where tenant_id = %s and period = %s and doc_type <> 'credit_note'", (tenant_id, period)).fetchone()
    ask = []
    words = blocked_rule.value.get("questions", {}) if listed is not None else {}
    for q in sorted(to_ask.values(), key=lambda q: -q["amount"]):
        guess = None
        if q["what"]:
            g = classify.choose_category(q.pop("ledger"), q.pop("narration"))
            guess = "business" if g["category"] == "NONE" else g["category"]
        flagged = guess not in (None, "business")
        ask.append({"supplier_key": q["supplier_key"], "supplier_name": q["supplier_name"], "amount": f"{q['amount']:.2f}", "bills": q["bills"], "what": q["what"], "guess": guess,
                    "question": (words.get(guess) or CATEGORIES[guess]) if flagged else None})
    ask.sort(key=lambda a: a["question"] is None)  # the doubtful ones first
    show = lambda k: {"amount": f"{total[k]:.2f}", "count": len(lists[k]), "items": sorted(lists[k], key=lambda i: -Decimal(i["amount"]))[:most]}
    return {
        "period": period, "approved": approved, "bills": loaded["n"], "compared": portal > 0 and loaded["n"] == len(items), "in_2b": portal, "has_2b": portal > 0,
        "safe": f"{sum(safe.values(), Decimal(0)):.2f}" if portal else None, "safe_by_tax": {h: f"{v:.2f}" for h, v in safe.items()} if portal else None,
        "claim_before_credit_notes": f"{total['claim']:.2f}", "table4": {k: {h: f"{x:.2f}" for h, x in v.items()} for k, v in table4.items()} if portal else None, "credit_notes": {"count": len(notes), "amount": f"{noted:.2f}"}, "from_earlier_months": f"{earlier:.2f}",
        "in_books": f"{loaded['t']:.2f}",
        "buckets": {k: show(k) for k in BUCKETS if k != "claim"}, "claim": show("claim"),
        "not_in_books": {"amount": f"{extra[0]['whole'] if extra else 0:.2f}", "count": extra[0]["n"] if extra else 0, "items": [{**{k: e[k] for k in ("supplier_name", "supplier_gstin", "invoice_no", "amount")}, "invoice_date": e["invoice_date"].isoformat()} for e in extra]},
        "questions": ask, "sells_exempt": exempt,
        "rules": [{"key": r.key, "state": r.state, "reason": r.reason} for r in (last_date, blocked_rule)],
    }


def signed_figures(conn, tenant_id: int, period: str) -> dict | None:
    """The claim as it stood when someone signed the month."""
    if conn.execute("select registration from tenant where id = %s", (tenant_id,)).fetchone()["registration"] != "regular":
        return None
    return summary(conn, tenant_id, period, True)["safe_by_tax"]


@router.get("/api/months/{month_id}/owner")
def get(month_id: int, user: User = Depends(current_user)):
    with connect() as conn:
        mo = _month(conn, user, month_id)
        scope.require_regular(conn, user.tenant_id)
        out = summary(conn, user.tenant_id, mo["period"], mo["status"] == "approved")
        waiting = conn.execute("select count(*)::int as n from intake_row r join intake_file f on f.id = r.file_id where r.tenant_id = %s and f.period = %s and r.state = 'review'", (user.tenant_id, mo["period"])).fetchone()["n"]
    return {**out, "id": mo["id"], "waiting": waiting}


class Answers(BaseModel):
    answers: dict[str, str]


@router.put("/api/owner/answers")
def put_answers(body: Answers, user: User = Depends(require("executive", "approver"))):
    if any(a not in KINDS for a in body.answers.values()):
        raise HTTPException(422, "Choose one of the listed answers")
    with connect() as conn:
        known = {supplier_key(r["supplier_gstin"], r["supplier_name"]) for r in conn.execute("select distinct supplier_gstin, supplier_name from book_record where tenant_id = %s", (user.tenant_id,)).fetchall()}
        if not set(body.answers) <= known:
            raise HTTPException(422, "One of these suppliers is not in your books")
        before = answers(conn, user.tenant_id)
        for k, a in body.answers.items():
            conn.execute("insert into purchase_answer (tenant_id, supplier_key, answer, answered_by) values (%s,%s,%s,%s) on conflict (tenant_id, supplier_key)"
                         " do update set answer = excluded.answer, answered_by = excluded.answered_by, answered_at = now()", (user.tenant_id, k, a, user.id))
        audit(conn, user, "purchase.answer", "purchase_answer", "batch", {k: before.get(k) for k in body.answers}, body.answers)
    return {"saved": len(body.answers)}


@router.get("/api/owner/answers")
def get_answers(user: User = Depends(current_user)):
    with connect() as conn:
        names = {supplier_key(r["supplier_gstin"], r["supplier_name"]): r["supplier_name"] for r in conn.execute("select distinct supplier_gstin, supplier_name from book_record where tenant_id = %s", (user.tenant_id,)).fetchall()}
        got = answers(conn, user.tenant_id)
    return sorted(({"supplier_key": k, "supplier_name": names.get(k, k), "answer": a} for k, a in got.items()), key=lambda x: x["supplier_name"].lower())


class Business(BaseModel):
    sells_exempt: bool


@router.put("/api/owner/business")
def put_business(body: Business, user: User = Depends(require("executive", "approver"))):
    with connect() as conn:
        before = conn.execute("select sells_exempt from tenant where id = %s", (user.tenant_id,)).fetchone()
        conn.execute("update tenant set sells_exempt = %s where id = %s", (body.sells_exempt, user.tenant_id))
        audit(conn, user, "business.sells_exempt", "tenant", user.tenant_id, dict(before), body.model_dump())
    return body.model_dump()
