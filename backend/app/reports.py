"""Summaries for people outside the month's work: a year file for an auditor, and one page for a lender or investor."""
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Response

from . import owner, pdf, xlsx
from .audit import audit
from .auth import User, auditor_months, current_user, require
from .db import connect
from .eligibility import scope

router = APIRouter()
STUCK = ("answer", "ask_ca", "missing", "confirm_pair", "differs", "other_month", "not_available", "carried")  # may still be claimed once something happens
LOST = ("too_late", "blocked", "given_up", "rounding")  # will not be claimed


def _sign_offs(conn, tenant_id: int) -> list[dict]:
    return conn.execute("select m.period, e.at, e.actor_email, e.role, e.before->>'status' as was, e.after->>'status' as now, e.after->'claimed' as claimed from audit_event e"
                        " join month m on m.tenant_id = e.tenant_id and e.object_id = m.id::text where e.tenant_id = %s and e.object_type = 'month' and e.action = 'month.status' order by e.id", (tenant_id,)).fetchall()


def _sum(d) -> Decimal | None:
    return sum((Decimal(v) for v in d.values()), Decimal(0)) if d else None


def _bucket(s: dict, keys) -> Decimal:
    return sum((Decimal(s["buckets"][k]["amount"]) for k in keys), Decimal(0))


@router.get("/api/years/{fy}/export.xlsx")
def year(fy: str, user: User = Depends(current_user)):
    """One financial year, such as 2026-27: each month's credit at sign-off and now, who signed, and every sign-off and reopening."""
    if len(fy) != 7 or not fy[:4].isdigit() or fy[4] != "-" or fy[5:] != f"{(int(fy[:4]) + 1) % 100:02d}":
        raise HTTPException(422, "Give the year as 2026-27")
    y = int(fy[:4])
    with connect() as conn:
        scope.require_regular(conn, user.tenant_id)
        seen = auditor_months(conn, user.id, user.tenant_id) if user.role == "auditor" else None
        months = [m for m in conn.execute("select id, period, status from month where tenant_id = %s and period between %s and %s order by period", (user.tenant_id, f"{y}-04", f"{y + 1}-03")).fetchall()
                  if seen is None or m["period"] in seen]
        events = [e for e in _sign_offs(conn, user.tenant_id) if e["period"] in {m["period"] for m in months}]
        t = conn.execute("select name, gstin from tenant where id = %s", (user.tenant_id,)).fetchone()
        rows = [[t["name"], t["gstin"]], ["Financial year", fy], ["Made on", date.today().isoformat()], ["From the company's own books and GSTR-2B. Nothing is filed, and a CA should check it."], [],
                ["Month", "Status", "Signed off by", "Signed off on", "Net credit at sign-off", "Net credit now", "Changed after sign-off", "Carried forward", "Not claimed or lost", "Times reopened"]]
        for m in months:
            s = owner.summary(conn, user.tenant_id, m["period"], m["status"] == "approved")
            signed = [e for e in events if e["period"] == m["period"] and e["now"] == "approved"]
            last = signed[-1] if signed and m["status"] == "approved" else None
            then, now = _sum(last and last["claimed"]), s["safe"] and Decimal(s["safe"])
            rows.append([m["period"], "Signed off" if m["status"] == "approved" else "Open", last and last["actor_email"], last and f"{last['at']:%Y-%m-%d}", then, now,
                         "" if then is None or now is None else ("Yes" if then != now else "No"), Decimal(s["buckets"]["carried"]["amount"]), _bucket(s, LOST),
                         sum(e["was"] == "approved" for e in events if e["period"] == m["period"])])
        log = [["Month", "When", "Who", "Role", "From", "To"]] + [[e["period"], f"{e['at']:%Y-%m-%d %H:%M}", e["actor_email"], e["role"], e["was"], e["now"]] for e in events]
        data = xlsx.workbook({"Year": (rows, 6), "Sign-offs and reopenings": (log, 1)})
        audit(conn, user, "year.export", "year", fy, None, {"months": len(months)})
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"content-disposition": f'attachment; filename="gst-year-{fy}.xlsx"', "cache-control": "private, no-store"})


def _rs(v: Decimal | None) -> str:
    return "-" if v is None else f"{v:,.2f}"


@router.get("/api/summary.pdf")
def lender(user: User = Depends(require("owner"))):
    """One page for a lender or investor: for the last 12 months held, credit that is safe, stuck and lost. The owner downloads it and sends it themselves."""
    with connect() as conn:
        scope.require_regular(conn, user.tenant_id)
        t = conn.execute("select name, gstin from tenant where id = %s", (user.tenant_id,)).fetchone()
        months = conn.execute("select period, status from month where tenant_id = %s order by period desc limit 12", (user.tenant_id,)).fetchall()[::-1]
        if not months:
            raise HTTPException(409, "No month is loaded yet")
        lines = [(16, True, [(50, t["name"])]), (10, False, [(50, f"GSTIN {t['gstin'] or 'not given'}   |   Input tax credit, {months[0]['period']} to {months[-1]['period']}   |   Made on {date.today():%d %b %Y}")]),
                 (9, False, [(50, "Safe: matches the supplier's own return and can be claimed. Stuck: waiting on a supplier, an answer or a CA, and can still be claimed")]),
                 (9, False, [(50, "by the date shown. Lost: past the last date, blocked by law, or given up. Amounts in rupees.")]), (6, False, []),
                 (10, True, [(50, "Month"), (115, "Status"), (300, "Safe", "r"), (390, "Stuck", "r"), (470, "Claim by", "r"), (545, "Lost", "r")])]
        total = dict.fromkeys(("safe", "stuck", "lost"), Decimal(0))
        for m in months:
            s = owner.summary(conn, user.tenant_id, m["period"], m["status"] == "approved")
            safe, stuck, lost = s["safe"] and Decimal(s["safe"]), _bucket(s, STUCK), _bucket(s, LOST)
            by = min((i["claim_by"] for k in STUCK for i in s["buckets"][k]["items"] if i["claim_by"]), default=None)
            for k, v in (("safe", safe), ("stuck", stuck), ("lost", lost)):
                total[k] += v or 0
            lines.append((10, False, [(50, m["period"]), (115, "Signed off" if m["status"] == "approved" else "Open, not final" if s["has_2b"] else "No GSTR-2B yet"),
                                      (300, _rs(safe), "r"), (390, _rs(stuck), "r"), (470, by or "-", "r"), (545, _rs(lost), "r")]))
        lines += [(10, True, [(50, "Total"), (300, _rs(total["safe"]), "r"), (390, _rs(total["stuck"]), "r"), (545, _rs(total["lost"]), "r")]), (10, False, []),
                  (9, False, [(50, "Prepared by the business from its own purchase books and the GSTR-2B statements it downloaded. Not audited, and nothing here is")]),
                  (9, False, [(50, "filed with the government. An open month can still change.")])]
        audit(conn, user, "summary.pdf", "tenant", user.tenant_id, None, {"months": len(months)})
    return Response(pdf.page(lines), media_type="application/pdf", headers={"content-disposition": 'attachment; filename="gst-credit-summary.pdf"', "cache-control": "private, no-store"})
