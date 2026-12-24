"""One Excel file for the CA: the GSTR-3B credit figures, every bill with where it stands, what is not in the books, credit notes, and what is carried over."""
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Response

from . import owner, xlsx
from .audit import audit
from .auth import User, current_user
from .db import connect
from .eligibility import scope
from .work import carried

router = APIRouter()
STATUS = {"reconciled": "Agrees", "mismatched": "Amounts differ", "only_in_books": "Not on the portal", "only_on_portal": "Not in the books", "mismatch_in_period": "On the portal in another month"}
DONE = {"carry": "Carried to next month", "accept": "Lower amount accepted", "not_claiming": "Not claiming", "not_ours": "Not our bill"}
PLACE = {"claim": "Safe to claim", "answer": "Waiting for an answer", "ask_ca": "Ask a CA", "blocked": "Blocked by law", "too_late": "Past the last date", "missing": "Supplier has not reported it",
         "confirm_pair": "Likely match, not confirmed", "differs": "Amount or tax type differs", "other_month": "Reported in another month", "not_available": "Portal says not available", "twice": "Entered twice",
         "rounding": "Rounding difference", "carried": "Carried forward", "given_up": "Not claiming"}
TABLE = [("4A5", "4(A)(5)", "All other ITC: what GSTR-2B shows as available, less credit notes, plus credit from earlier months taken now"),
         ("4B1", "4(B)(1)", "Reversed for good: blocked by law"), ("4B2", "4(B)(2)", "Reversed for now: in GSTR-2B but not claimed this month"),
         ("4C", "4(C)", "Net credit from these lines: safe to claim"), ("4D1", "4(D)(1)", "Earlier reversals taken back, already inside 4(A)(5)"),
         ("4D2", "4(D)(2)", "Shown by the portal as not available")]
NOT_HERE = "Not worked out here, so add them yourself: imports, reverse charge and ISD credit (4(A)(1) to (4)), and reversals for bills not paid in time, exempt or personal use, and banks (4(B))."
HEADS = ("igst", "cgst", "sgst")


def _d(v) -> Decimal | None:
    return None if v is None else Decimal(v)


def build(conn, tenant_id: int, month: dict) -> bytes:
    period, t = month["period"], conn.execute("select name, gstin from tenant where id = %s", (tenant_id,)).fetchone()
    s = owner.summary(conn, tenant_id, period, month["status"] == "approved")
    signed = conn.execute("select actor_email, at, after from audit_event where tenant_id = %s and object_type = 'month' and object_id = %s and action = 'month.status' order by id desc limit 1", (tenant_id, str(month["id"]))).fetchone()
    top = [[t["name"], t["gstin"]], ["Return period", period], ["Made on", date.today().isoformat()],
           ["Status", f"Signed off by {signed['actor_email']} on {signed['at']:%Y-%m-%d}" if month["status"] == "approved" and signed else "Not signed off yet"]]
    if month["status"] == "approved" and signed and (was := signed["after"].get("claimed")) and s["safe_by_tax"] and was != s["safe_by_tax"]:
        top.append(["Changed since sign-off", "At sign-off the net credit was IGST " + ", ".join((was["igst"], f"CGST {was['cgst']}", f"SGST {was['sgst']}"))])
    top += [["Figures to help prepare the return. Nothing is filed, and a CA should check them."], []]
    head = len(top) + 1
    top.append(["GSTR-3B line", "What it is", "IGST", "CGST", "SGST"])
    if s["table4"]:
        top += [[line, what, *(Decimal(s["table4"][k][h]) for h in HEADS)] for k, line, what in TABLE]
    else:
        top.append(["", "No GSTR-2B is loaded for this month, so no figure can be given"])
    top += [[], [NOT_HERE], [], ["Where the tax in the books stands", "", "Tax", "Bills"]]
    top += [[PLACE[k], "", Decimal(b["amount"]), b["count"]] for k, b in [("claim", s["claim"]), *s["buckets"].items()] if b["count"]]
    top += [["Tax in the books", "", Decimal(s["in_books"]), s["bills"]], ["Credit notes taken off", "", -Decimal(s["credit_notes"]["amount"]), s["credit_notes"]["count"]]]

    rows = conn.execute(
        "select b.side, b.status, b.duplicate, b.settled, b.resolution, b.note, b.due_on, a.email as assignee, b.doc_type, k.supplier_name, k.supplier_gstin, k.invoice_no, k.invoice_date, k.ledger, k.taxable, k.igst, k.cgst, k.sgst,"
        " p.supplier_name as p_name, p.supplier_gstin as p_gstin, p.invoice_no as p_no, p.invoice_date as p_date, p.period as p_period, p.taxable as p_taxable, p.igst as p_igst, p.cgst as p_cgst, p.sgst as p_sgst, p.itc_available"
        " from bill_state b left join book_record k on b.side = 'book' and k.id = b.record_id left join portal_record p on p.id = case when b.side = 'portal' then b.record_id else b.partner_id end"
        " left join app_user a on a.id = b.assignee where b.tenant_id = %s and b.period = %s and (b.side = 'book' or b.status = 'only_on_portal')"
        " order by coalesce(k.supplier_name, p.supplier_name), coalesce(k.invoice_date, p.invoice_date), b.record_id", (tenant_id, period)).fetchall()
    state = lambda r: ("Entered twice" if r["duplicate"] else STATUS[r["status"]])  # noqa: E731
    done = lambda r: (DONE.get(r["resolution"], "Rejected in IMS") if r["settled"] else "", r["note"], r["assignee"], r["due_on"])  # noqa: E731
    day = lambda d: d and d.isoformat()  # noqa: E731
    bills, notes, extra = [["Status", "Supplier", "GSTIN", "Bill no", "Bill date", "Ledger", "Taxable", "IGST", "CGST", "SGST", "Portal bill no", "Portal month", "Portal taxable", "Portal IGST", "Portal CGST", "Portal SGST",
                            "Tax difference", "Portal: credit available", "Settled as", "Why", "Given to", "Due"]], [], [["Supplier", "GSTIN", "Bill no", "Bill date", "Taxable", "IGST", "CGST", "SGST", "Credit available", "Settled as", "Why", "Given to", "Due"]]
    for r in rows:
        theirs = (_d(r["p_taxable"]), _d(r["p_igst"]), _d(r["p_cgst"]), _d(r["p_sgst"]))
        if r["side"] == "portal":
            line = [r["p_name"], r["p_gstin"], r["p_no"], day(r["p_date"]), *theirs]
            if r["doc_type"] == "credit_note":
                notes.append([state(r), *line[:4], None, None, None, None, r["p_no"], r["p_period"], *theirs])
            else:
                extra.append([*line, "Yes" if r["itc_available"] == "Y" else "No", *done(r)])
            continue
        ours = (r["taxable"], r["igst"], r["cgst"], r["sgst"])
        line = [state(r), r["supplier_name"], r["supplier_gstin"], r["invoice_no"], day(r["invoice_date"])]
        if r["doc_type"] == "credit_note":
            notes.append([*line, *ours, r["p_no"], r["p_period"], *theirs])
        else:
            bills.append([*line, r["ledger"], *ours, r["p_no"], r["p_period"], *theirs, None if r["p_no"] is None else sum(theirs[1:]) - sum(ours[1:]), r["itc_available"] and ("Yes" if r["itc_available"] == "Y" else "No"), *done(r)])
    old = [["From month", "Status", "Supplier", "GSTIN", "Bill no", "Bill date", "Tax waiting", "Why", "Given to", "Due"]] + [
        [r["period"], STATUS[r["status"]], r["supplier_name"], r["gstin"], r["invoice_no"], r["invoice_date"], Decimal(r["waiting"]), r["note"], r["assignee_email"], r["due_on"]] for r in carried(conn, tenant_id, period)]
    return xlsx.workbook({"GSTR-3B figures": (top, head), "Bills": (bills, 1), "Not in books": (extra, 1),
                          "Credit notes": ([["Status", "Supplier", "GSTIN", "Note no", "Note date", "Taxable", "IGST", "CGST", "SGST", "Portal note no", "Portal month", "Portal taxable", "Portal IGST", "Portal CGST", "Portal SGST"], *notes], 1),
                          "From earlier months": (old, 1)})


@router.get("/api/months/{month_id}/export.xlsx")
def export(month_id: int, user: User = Depends(current_user)):
    with connect() as conn:
        mo = owner._month(conn, user, month_id)
        scope.require_regular(conn, user.tenant_id)
        data = build(conn, user.tenant_id, mo)
        audit(conn, user, "month.export", "month_file", month_id, None, {"period": mo["period"]})
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"content-disposition": f'attachment; filename="gst-reconciliation-{mo["period"]}.xlsx"', "cache-control": "private, no-store"})
