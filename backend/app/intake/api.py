import hashlib
import json
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..audit import audit, month_changed
from ..auto import after_change
from ..auth import User, current_user, require
from ..db import connect
from ..eligibility import scope
from ..match import normalise as mn
from ..match.probable import canonical, fy_tokens
from ..match.run import run_matching
from . import evalset, gstr2b, mapping as mp
from .normalise import date_order, normalise
from .read import Unreadable, read

router = APIRouter()
WHO = ("executive", "approver", "ca")
PERIOD = r"^\d{4}-(0[1-9]|1[0-2])$"


class Upload(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    period: str = Field(pattern=PERIOD)
    text: str | None = None
    base64: str | None = None
    use_model: bool = False


def _parse(conn, user: User, body: Upload):
    try:
        kind, heads, rows = read(body.name, body.text, body.base64)
    except Unreadable as e:
        raise HTTPException(422, str(e))
    if kind == "tally":  # our own headings, so nothing to ask
        return kind, heads, rows, [{"header": h, "field": mp.SYNONYMS[mp.squash(h)], "how": "known"} for h in heads]
    cols = mp.resolve(conn, user.tenant_id, heads, rows, body.use_model)
    return kind, heads, rows, cols


@router.post("/api/intake/preview")
def preview(body: Upload, user: User = Depends(require(*WHO))):
    """Reads the file and shows how each header would be mapped. Nothing is stored."""
    with connect() as conn:
        kind, heads, rows, cols = _parse(conn, user, body)
    m = mp.fields(cols)
    missing = [f for f in mp.REQUIRED if f not in m]
    return {"kind": kind, "rows": len(rows), "columns": cols, "missing": missing, "sample": rows[:3], "fields": list(mp.FIELDS)}


def _open_month(conn, tenant_id: int, period: str) -> int:
    """The month to load into. A signed-off month takes nothing new until someone reopens it."""
    conn.execute("insert into month (tenant_id, period, status, invoice_count) values (%s,%s,'open',0) on conflict do nothing", (tenant_id, period))
    m = conn.execute("select id, status from month where tenant_id = %s and period = %s for update", (tenant_id, period)).fetchone()
    if m["status"] == "approved":
        raise HTTPException(409, "This month is already signed off. Reopen it before adding or changing its bills")
    return m["id"]


def rematch(conn, tenant_id: int, period: str) -> bool:
    """Compares the two sides again after either changed. Nothing is compared until this month has a GSTR-2B."""
    if not conn.execute("select 1 from portal_record where tenant_id = %s and period = %s limit 1", (tenant_id, period)).fetchone():
        return False
    run_matching(conn, tenant_id)
    return True


class Statement(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    period: str = Field(pattern=PERIOD)
    text: str | None = None
    base64: str | None = None


@router.post("/api/intake/gstr2b")
def load_2b(body: Statement, user: User = Depends(require("executive", "approver"))):
    """Loads the month's GSTR-2B. Loading a newer copy replaces the older one; entries still in it keep their identity, so decisions made on them stay."""
    try:
        got = gstr2b.parse(body.name, body.text, body.base64)
    except Unreadable as e:
        raise HTTPException(422, str(e))
    if got["period"] and got["period"] != body.period:
        raise HTTPException(422, f"This GSTR-2B is for {got['period']}, but the month chosen is {body.period}. Choose {got['period']}, or upload the right file")
    if not got["records"]:
        raise HTTPException(422, "This GSTR-2B has no invoices in it, so there is nothing to compare")
    t = user.tenant_id
    with connect() as conn:
        scope.require_regular(conn, t)
        mine = conn.execute("select gstin from tenant where id = %s", (t,)).fetchone()["gstin"]
        if got["gstin"] and mine and got["gstin"] != mine:
            raise HTTPException(422, f"This GSTR-2B belongs to GSTIN {got['gstin']}, not to your business ({mine})")
        mid = _open_month(conn, t, body.period)
        ids = []
        cols = ("supplier_gstin", "supplier_name", "invoice_no", "invoice_date", "taxable", "igst", "cgst", "sgst", "supplier_filing_date", "itc_available", "doc_type")
        for r in got["records"]:
            ids.append(conn.execute(
                f"insert into portal_record (tenant_id, period, {', '.join(cols)}) values (%s, %s{', %s' * len(cols)})"
                f" on conflict (tenant_id, period, supplier_gstin, doc_type, invoice_no) do update set {', '.join(f'{c} = excluded.{c}' for c in cols)} returning id",
                (t, body.period, *(r[c] for c in cols))).fetchone()["id"])
        gone = [r["id"] for r in conn.execute("select id from portal_record where tenant_id = %s and period = %s and not id = any(%s)", (t, body.period, ids)).fetchall()]
        conn.execute("delete from match_proposal where portal_id = any(%s)", (gone,))
        conn.execute("delete from ims_decision where tenant_id = %s and portal_id = any(%s)", (t, gone))
        for table in ("work_item", "work_comment"):
            conn.execute(f"delete from {table} where side = 'portal' and record_id = any(%s)", (gone,))
        month_changed(conn, user, body.period)
        conn.execute("delete from portal_record where id = any(%s)", (gone,))
        rematch(conn, t, body.period)
        after_change(conn, user, body.period)
        out = {"month_id": mid, "loaded": len(ids), "removed": len(gone), "skipped": got["skipped"], "said_period": got["period"] is not None}
        audit(conn, user, "intake.gstr2b", "month", mid, None, {"name": body.name, **out})
    return out


class Confirm(BaseModel):
    columns: dict[str, str]  # header -> field, or "ignore"


@router.put("/api/intake/mapping")
def confirm(body: Confirm, user: User = Depends(require(*WHO))):
    """A person's confirmation: saved for this company and used first from now on."""
    used = [f for f in body.columns.values() if f != mp.IGNORE]
    if any(f not in mp.FIELDS for f in used):
        raise HTTPException(422, "Unknown field")
    once = [f for f in used if f not in mp.ADDED]
    if len(set(once)) != len(once):
        raise HTTPException(422, "The same meaning is chosen for two columns. Choose it once and mark the other as not needed. Only amounts before tax and taxes can come from several columns, which are added up")
    with connect() as conn:
        for h, f in body.columns.items():
            conn.execute("insert into column_map (tenant_id, header, field, confirmed_by) values (%s,%s,%s,%s)"
                         " on conflict (tenant_id, header) do update set field = excluded.field, confirmed_by = excluded.confirmed_by", (user.tenant_id, mp.squash(h), f, user.id))
        audit(conn, user, "intake.mapping", "column_map", "batch", None, body.columns)
    return {"saved": len(body.columns)}


@router.get("/api/intake/mapping")
def saved(user: User = Depends(current_user)):
    with connect() as conn:
        return conn.execute("select header, field from column_map where tenant_id = %s order by header", (user.tenant_id,)).fetchall()


def _insert(conn, tenant_id: int, period: str, rec: dict) -> int:
    n = conn.execute("select coalesce(max(row_no), 0) + 1 as n from book_record where tenant_id = %s and period = %s", (tenant_id, period)).fetchone()["n"]
    return conn.execute(
        "insert into book_record (tenant_id, period, row_no, supplier_name, supplier_gstin, invoice_no, invoice_date, taxable, igst, cgst, sgst, total, ledger, narration, doc_type)"
        " values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id",
        (tenant_id, period, n, rec["supplier_name"] or "", rec["supplier_gstin"], rec["invoice_no"], rec["invoice_date"], rec["taxable"], rec["igst"], rec["cgst"], rec["sgst"], rec["total"], rec["ledger"] or "", rec["narration"] or None, rec.get("doc_type") or "invoice")).fetchone()["id"]


def _bill_keys(rec: dict) -> set:
    """Every way this bill could already be known: the same number, or the same number written differently for the same amount. Numbers restart each
    financial year. A supplier with no GSTIN is told apart by name."""
    g, no, kind, day = mn.gstin(rec["supplier_gstin"] or "")[0], mn.invno(rec["invoice_no"] or "")[0], rec.get("doc_type") or "invoice", rec["invoice_date"]
    if not no or not day:
        return set()
    day = day if isinstance(day, date) else date.fromisoformat(day)
    amount = None if rec["taxable"] is None else mn.paise(rec["taxable"])
    if not g or g == "UNREGISTERED":
        return {(" ".join((rec["supplier_name"] or "").lower().split()), no.lower(), kind, day, amount)}
    year = fy_tokens(day)[1]
    return {(g, no, kind, year), (g, canonical(no, day) or no, kind, year, amount)}


def _in_books(conn, tenant_id: int) -> set:
    return set().union(*(_bill_keys(r) for r in conn.execute("select supplier_name, supplier_gstin, invoice_no, invoice_date, taxable, doc_type from book_record where tenant_id = %s", (tenant_id,)).fetchall()))


def _usable(rec: dict) -> bool:
    return all(rec.get(k) not in (None, "") for k in ("invoice_no", "invoice_date", "taxable", "igst", "cgst", "sgst", "total"))


def _recheck(rec: dict, period: str) -> tuple[dict, list[str]]:
    """The load checks again, on the values about to reach the books."""
    text = {k: str(v if v is not None else "") for k, v in rec.items()}
    new, flags = normalise(text, {k: k for k in mp.FIELDS}, period, "day")
    if new["supplier_gstin"] == "UNREGISTERED":  # how a person says the supplier has no GSTIN
        flags.remove("gstin_invalid")
    # an amount that could not be read must be typed in: a blank would otherwise count as zero
    flags += [f"{k}_unreadable" for k in ("taxable", "igst", "cgst", "sgst", "total") if text.get(k, "") == ""]
    return new, flags


@router.post("/api/intake/commit")
def commit(body: Upload, user: User = Depends(require(*WHO))):
    """Rows that pass every check go to the books. Rows with a flag are kept for a person and never reach matching until accepted."""
    raw = (body.text or body.base64 or "").encode()
    digest = hashlib.sha256(raw).hexdigest()
    with connect() as conn:
        kind, heads, rows, cols = _parse(conn, user, body)
        m = mp.fields([c for c in cols if c["how"] in ("saved", "known")])
        loose = [c["header"] for c in cols if c["field"] and c["how"] not in ("saved", "known")]
        if loose:
            raise HTTPException(409, f"A person must confirm the mapping of: {', '.join(loose)}")
        missing = [f for f in mp.REQUIRED if f not in m]
        if missing:
            raise HTTPException(422, f"No column is mapped to: {', '.join(missing)}")
        if conn.execute("select 1 from intake_file where tenant_id = %s and sha256 = %s and period = %s", (user.tenant_id, digest, body.period)).fetchone():
            raise HTTPException(409, "This file was already loaded for this month")
        _open_month(conn, user.tenant_id, body.period)
        # Bills already there before this file: the same bill again waits for a person instead of being counted twice.
        there = _in_books(conn, user.tenant_id)
        waiting = {json.dumps(r["raw"], sort_keys=True) for r in conn.execute("select raw from intake_row where tenant_id = %s and state = 'review'", (user.tenant_id,)).fetchall()}  # the same line, still waiting for a person
        known = 0
        fid = conn.execute("insert into intake_file (tenant_id, name, kind, sha256, period, received_by) values (%s,%s,%s,%s,%s,%s) returning id", (user.tenant_id, body.name, kind, digest, body.period, user.id)).fetchone()["id"]
        clean = review = 0
        col = m["invoice_date"] if isinstance(m["invoice_date"], str) else m["invoice_date"][0]
        order = date_order([r.get(col, "") for r in rows])
        for i, r in enumerate(rows, 1):
            rec, flags = normalise(r, m, body.period, order)
            if _bill_keys(rec) & there or json.dumps(r, sort_keys=True) in waiting:
                flags.append("already_in_books")
                known += 1
            if flags or not _usable(rec):
                review += 1
                conn.execute("insert into intake_row (file_id, tenant_id, row_no, raw, record, flags, state) values (%s,%s,%s,%s,%s,%s,'review')", (fid, user.tenant_id, i, Jsonb(r), Jsonb(rec), Jsonb(flags)))
            else:
                clean += 1
                bid = _insert(conn, user.tenant_id, body.period, rec)
                conn.execute("insert into intake_row (file_id, tenant_id, row_no, raw, record, flags, state, book_id) values (%s,%s,%s,%s,%s,%s,'clean',%s)", (fid, user.tenant_id, i, Jsonb(r), Jsonb(rec), Jsonb(flags), bid))
        if known == len(rows):  # leaving here undoes everything above
            raise HTTPException(409, "Every bill in this file is already in your books or waiting for your check, so nothing was added")
        month_changed(conn, user, body.period)
        conn.execute("update month set invoice_count = (select count(*) from book_record where tenant_id = %s and period = %s) where tenant_id = %s and period = %s", (user.tenant_id, body.period, user.tenant_id, body.period))
        rematch(conn, user.tenant_id, body.period)
        after_change(conn, user, body.period)
        audit(conn, user, "intake.commit", "intake_file", fid, None, {"name": body.name, "clean": clean, "review": review})
    return {"file_id": fid, "clean": clean, "review": review, "already": known, "month_first": order == "month"}


@router.post("/api/intake/reject-known")
def reject_known(user: User = Depends(require(*WHO))):
    """Turns down every waiting row whose only problem is that the bill is already in the books."""
    with connect() as conn:
        ids = [r["id"] for r in conn.execute("update intake_row set state = 'rejected', decided_by = %s where tenant_id = %s and state = 'review' and flags = '[\"already_in_books\"]'::jsonb returning id", (user.id, user.tenant_id)).fetchall()]
        conn.execute("update extracted_field set review_state = 'rejected' where row_id = any(%s) and review_state = 'open'", (ids,))
        audit(conn, user, "intake.reject", "intake_row", "batch", {"flags": ["already_in_books"]}, {"rows": ids})
    return {"rejected": len(ids)}


@router.get("/api/intake/review")
def review(user: User = Depends(current_user)):
    with connect() as conn:
        return conn.execute(
            "select r.id, f.name as file, f.period, r.row_no, r.raw, r.record, r.flags from intake_row r join intake_file f on f.id = r.file_id"
            " where r.tenant_id = %s and r.state = 'review' order by r.id limit 500", (user.tenant_id,)).fetchall()


class Decision(BaseModel):
    decision: str = Field(pattern="^(accept|reject)$")
    fix: dict[str, str] | None = None
    checked: bool = False  # the person compared a doubtful photo reading with the bill


@router.post("/api/intake/rows/{row_id}/decision")
def decide(row_id: int, body: Decision, user: User = Depends(require(*WHO))):
    """Accepting is a person's confirmation of the values as shown, or as corrected in `fix`; only then does the row reach the books."""
    with connect() as conn:
        r = conn.execute("select r.*, f.period from intake_row r join intake_file f on f.id = r.file_id where r.id = %s and r.tenant_id = %s for update of r", (row_id, user.tenant_id)).fetchone()
        if not r:
            raise HTTPException(404, "No such row")
        if r["state"] != "review":
            raise HTTPException(409, "Already decided")
        rec = dict(r["record"])
        if body.decision == "accept":
            _open_month(conn, user.tenant_id, r["period"])
            for k, v in (body.fix or {}).items():
                if k not in mp.FIELDS:
                    raise HTTPException(422, f"Unknown field {k}")
                rec[k] = v
            rec, problems = _recheck(rec, r["period"])
            if problems:
                raise HTTPException(422, "Correct these before accepting: " + ", ".join(p.replace("_", " ") for p in problems))
            if not body.checked and any(f.startswith(("low_trust:", "not_tax_invoice:")) for f in r["flags"]):
                raise HTTPException(422, "Compare the values with the bill and tick the box before accepting")
            bid = _insert(conn, user.tenant_id, r["period"], rec)
            conn.execute("update intake_row set state = 'accepted', record = %s, book_id = %s, decided_by = %s where id = %s", (Jsonb(rec), bid, user.id, row_id))
            conn.execute("update extracted_field set review_state = 'confirmed' where row_id = %s and review_state = 'open'", (row_id,))
            conn.execute("update month set invoice_count = (select count(*) from book_record where tenant_id = %s and period = %s) where tenant_id = %s and period = %s", (user.tenant_id, r["period"], user.tenant_id, r["period"]))
            month_changed(conn, user, r["period"])
            rematch(conn, user.tenant_id, r["period"])
            after_change(conn, user, r["period"])
        else:
            conn.execute("update intake_row set state = 'rejected', decided_by = %s where id = %s", (user.id, row_id))
            conn.execute("update extracted_field set review_state = 'rejected' where row_id = %s and review_state = 'open'", (row_id,))
        audit(conn, user, f"intake.{body.decision}", "intake_row", row_id, {"flags": r["flags"], "record": r["record"]}, {"fix": body.fix})
    return {"state": "accepted" if body.decision == "accept" else "rejected"}


@router.get("/api/intake/eval")
def eval_(user: User = Depends(current_user)):
    return {"synthetic": True, **evalset.run()}
