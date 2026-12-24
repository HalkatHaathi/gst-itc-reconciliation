from datetime import date
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.eligibility import payments as pay
from app.main import app
from app.match.run import run_matching
from app.rules import table

DAYS = 100  # a made-up period for the arithmetic; the real one is a rule-table value


def inv(total="1180.00", tax="180.00", on=date(2026, 1, 10)):
    return pay.Inv(1, "T-1", "27AAAAA0000A1Z5", on, D(total), D(tax))


def P(on, amt, src="ledger"):
    return pay.Pay(on, D(amt), src)


def simple(lines):
    return [(l["kind"], l["date"].isoformat(), str(l["amount"])) for l in lines]


# ---- hand-computed cases for the payment-period rule: invoice 2026-01-10, 100 days, so due 2026-04-20 ----

def test_unpaid_is_reversed_in_full_the_day_after_the_due_date():
    assert simple(pay.rule_37_lines(inv(), [], DAYS, date(2026, 6, 30))) == [("reverse", "2026-04-21", "180.00")]


def test_nothing_is_reversed_on_or_before_the_due_date():
    assert pay.rule_37_lines(inv(), [], DAYS, date(2026, 4, 20)) == []


def test_paid_in_full_in_time_reverses_nothing_and_the_due_date_itself_is_in_time():
    assert pay.rule_37_lines(inv(), [P(date(2026, 3, 1), "1180")], DAYS, date(2026, 12, 31)) == []
    assert pay.rule_37_lines(inv(), [P(date(2026, 4, 20), "1180")], DAYS, date(2026, 12, 31)) == []


def test_a_day_late_counts_as_late():
    assert simple(pay.rule_37_lines(inv(), [P(date(2026, 4, 21), "1180")], DAYS, date(2026, 12, 31))) == [("reverse", "2026-04-21", "180.00"), ("reclaim", "2026-04-21", "180.00")]


def test_half_paid_in_time_reverses_half_the_tax_then_reclaims_it_when_the_rest_is_paid():
    got = pay.rule_37_lines(inv(), [P(date(2026, 4, 20), "590"), P(date(2026, 6, 15), "590")], DAYS, date(2026, 12, 31))
    assert simple(got) == [("reverse", "2026-04-21", "90.00"), ("reclaim", "2026-06-15", "90.00")]


def test_instalments_after_the_due_date_reclaim_in_proportion():
    got = pay.rule_37_lines(inv(), [P(date(2026, 5, 2), "295"), P(date(2026, 5, 20), "885")], DAYS, date(2026, 12, 31))
    assert simple(got) == [("reverse", "2026-04-21", "180.00"), ("reclaim", "2026-05-02", "45.00"), ("reclaim", "2026-05-20", "135.00")]


def test_cents_never_leak_when_a_payment_does_not_divide_evenly():
    got = pay.rule_37_lines(inv("30.00", "10.00"), [P(date(2026, 5, 1), "10"), P(date(2026, 5, 2), "10"), P(date(2026, 5, 3), "10")], DAYS, date(2026, 12, 31))
    assert simple(got) == [("reverse", "2026-04-21", "10.00"), ("reclaim", "2026-05-01", "3.33"), ("reclaim", "2026-05-02", "3.33"), ("reclaim", "2026-05-03", "3.34")]


def test_payments_after_the_as_of_date_are_not_counted_and_overpayment_is_capped():
    got = pay.rule_37_lines(inv(), [P(date(2026, 5, 2), "295"), P(date(2026, 9, 1), "885")], DAYS, date(2026, 6, 30))
    assert simple(got) == [("reverse", "2026-04-21", "180.00"), ("reclaim", "2026-05-02", "45.00")]
    over = pay.rule_37_lines(inv(), [P(date(2026, 5, 2), "5000")], DAYS, date(2026, 12, 31))
    assert sum(l["amount"] for l in over if l["kind"] == "reclaim") == D("180.00")


def test_a_zero_total_invoice_is_ignored():
    assert pay.rule_37_lines(inv("0", "0"), [], DAYS, date(2027, 1, 1)) == []


def test_rule_values_must_have_the_expected_shape():
    assert pay.days_ok({"days": 30}) == 30 and pay.days_ok({"days": 0}) is None and pay.days_ok({"days": True}) is None and pay.days_ok(None) is None
    assert pay.cutoff_ok({"month": 9, "day": 30}) and not pay.cutoff_ok({"month": 13, "day": 1}) and not pay.cutoff_ok({"month": 9})


# ---- the supplier-unpaid rule: first occurrence of the cut-off date after the financial year end ----

CUT = {"month": 9, "day": 30}


def test_the_cutoff_falls_after_the_financial_year_end_of_the_invoice():
    assert simple(pay.rule_37a_lines(inv(on=date(2026, 6, 10)), None, CUT, date(2027, 12, 31))) == [("reverse", "2027-09-30", "180.00")]
    assert simple(pay.rule_37a_lines(inv(on=date(2027, 2, 10)), None, CUT, date(2027, 12, 31))) == [("reverse", "2027-09-30", "180.00")]
    assert simple(pay.rule_37a_lines(inv(on=date(2027, 4, 5)), None, CUT, date(2028, 12, 31))) == [("reverse", "2028-09-30", "180.00")]


def test_nothing_before_the_cutoff_or_if_the_supplier_paid_by_it():
    assert pay.rule_37a_lines(inv(on=date(2026, 6, 10)), None, CUT, date(2027, 9, 29)) == []
    assert pay.rule_37a_lines(inv(on=date(2026, 6, 10)), date(2027, 9, 30), CUT, date(2027, 12, 31)) == []


def test_credit_is_reclaimed_the_day_the_supplier_pays():
    got = pay.rule_37a_lines(inv(on=date(2026, 6, 10)), date(2027, 11, 5), CUT, date(2027, 12, 31))
    assert simple(got) == [("reverse", "2027-09-30", "180.00"), ("reclaim", "2027-11-05", "180.00")]
    assert simple(pay.rule_37a_lines(inv(on=date(2026, 6, 10)), date(2027, 11, 5), CUT, date(2027, 10, 31))) == [("reverse", "2027-09-30", "180.00")]


def test_unpaid_share_for_the_ageing_table():
    assert pay.unpaid_share(inv(), [P(date(2026, 2, 1), "180")], date(2026, 3, 1)) == D("1000.00")
    assert pay.unpaid_share(inv(), [P(date(2026, 2, 1), "5000")], date(2026, 3, 1)) == D("0")


# ---- the worksheet, through the API ----

@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def clean(client):
    wipe()
    yield
    wipe()


def wipe():
    with connect() as conn:
        conn.execute("delete from payment")
        conn.execute("delete from bank_line")
        conn.execute("delete from supplier_tax_status")
        conn.execute("delete from book_record where invoice_no like 'PAYTEST-%'")
        conn.execute("delete from rule")
        table.seed(conn)
        run_matching(conn, 1)


def hdr(client, email):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def verify(client, key, value):
    ca = hdr(client, "ca@a.test")
    rid = next(r["id"] for r in client.get("/api/rules", headers=ca).json() if r["key"] == key)
    assert client.post(f"/api/rules/{rid}/resolve", json={"outcome": "revised", "source_checked": "test", "new_value": value}, headers=ca).status_code == 200


def month(client, h):
    return next(m["id"] for m in client.get("/api/months", headers=h).json() if m["period"] == "2026-11")


def add_invoice(no, on="2026-11-05", total="1180.00", gstin="27AAAAA0000A1Z5"):
    with connect() as conn:
        n = conn.execute("select coalesce(max(row_no), 0) + 1 as n from book_record where tenant_id = 1 and period = '2026-11'").fetchone()["n"]
        return conn.execute(
            "insert into book_record (tenant_id, period, row_no, supplier_name, supplier_gstin, invoice_no, invoice_date, taxable, igst, cgst, sgst, total, ledger)"
            " values (1, '2026-11', %s, 'Pay Test Supplier', %s, %s, %s, 1000, 0, 90, 90, %s, 'Freight') returning id", (n, gstin, no, on, total)).fetchone()["id"]


def sheet(client, for_period, who="executive@a.test"):
    h = hdr(client, who)
    r = client.get(f"/api/months/{month(client, h)}/payment-worksheet", params={"for_period": for_period}, headers=h)
    assert r.status_code == 200, r.text
    mine = r.json()
    mine["lines"] = [l for l in mine["lines"] if l["invoice_no"].startswith("PAYTEST-")]
    return mine


def pay_in(client, rows, who="executive@a.test"):
    return client.post("/api/payments", json={"payments": rows}, headers=hdr(client, who))


def test_the_worksheet_is_a_working_paper_and_a_rule_still_marked_needs_ca_computes_nothing(client):
    add_invoice("PAYTEST-1")
    pay_in(client, [{"invoice_no": "PAYTEST-1", "paid_on": "2026-11-20", "amount": "100"}])
    s = sheet(client, "2027-06")
    assert "Working paper" in s["note"] and s["lines"] == [] and s["rules"]["rule_37a_cutoff"]["state"] == "Needs CA" and s["rules"]["rule_37_days"]["state"] == "Standard rule"
    assert any("Needs CA" in n for n in s["notes"])
    assert s["ageing"] and any(b["count"] for b in s["ageing"])  # the ageing is fact, so it is still shown


def test_no_payments_loaded_means_no_reversal_rather_than_reversing_everything(client):
    add_invoice("PAYTEST-1")
    verify(client, "rule_37_days", {"days": DAYS})
    s = sheet(client, "2027-06")
    assert s["lines"] == [] and s["payments_loaded"] is False and any("No payment has been loaded" in n for n in s["notes"])


def test_dates_come_from_the_rule_table_and_the_lines_land_in_the_month_they_fall_in(client):
    add_invoice("PAYTEST-1", "2026-11-05")  # due 2027-02-13, reversed on 2027-02-14
    add_invoice("PAYTEST-2", "2026-11-05")
    pay_in(client, [{"invoice_no": "PAYTEST-2", "paid_on": "2027-01-10", "amount": "1180"}])
    verify(client, "rule_37_days", {"days": DAYS})
    feb = sheet(client, "2027-02")
    assert [(l["invoice_no"], l["kind"], l["date"], l["amount"], l["state"]) for l in feb["lines"]] == [("PAYTEST-1", "reverse", "2027-02-14", "180.00", "Verified")]
    assert sheet(client, "2027-03")["lines"] == [] and sheet(client, "2027-01")["lines"] == []
    with connect() as conn:  # a changed rule value moves the dates with no code change
        conn.execute("update rule set value = '{\"days\": 60}' where key = 'rule_37_days'")
    # at 60 days the second invoice's payment on 2027-01-10 is late too: reversed the day after the due date, reclaimed on payment
    assert sorted((l["invoice_no"], l["kind"], l["date"]) for l in sheet(client, "2027-01")["lines"]) == [("PAYTEST-1", "reverse", "2027-01-05"), ("PAYTEST-2", "reclaim", "2027-01-10"), ("PAYTEST-2", "reverse", "2027-01-05")]
    assert sheet(client, "2027-02")["lines"] == []


def test_a_late_payment_in_a_later_month_is_a_reclaim_line_there(client):
    add_invoice("PAYTEST-1")
    pay_in(client, [{"invoice_no": "PAYTEST-1", "paid_on": "2027-04-02", "amount": "1180"}])
    verify(client, "rule_37_days", {"days": DAYS})
    apr = sheet(client, "2027-04")
    assert [(l["kind"], l["date"], l["amount"], l["payment_source"]) for l in apr["lines"]] == [("reclaim", "2027-04-02", "180.00", "ledger")]
    assert apr["totals"]["reclaim"] != "0.00"


def test_a_bank_line_stays_an_unverified_lead_until_a_person_links_it(client):
    bid = add_invoice("PAYTEST-1")
    add_invoice("PAYTEST-2")
    pay_in(client, [{"invoice_no": "PAYTEST-2", "paid_on": "2026-12-01", "amount": "1180"}])  # so payments count as loaded
    verify(client, "rule_37_days", {"days": DAYS})
    ex = hdr(client, "executive@a.test")
    assert client.post("/api/bank-lines", json={"lines": [{"line_date": "2027-04-02", "amount": "1180.00", "narration": "NEFT PAYTEST-1 Pay Test Supplier"}]}, headers=ex).status_code == 200
    ln = client.get("/api/bank-lines", headers=ex).json()[0]
    assert ln["state"] == "Unverified lead" and ln["suggested_invoice"] == "PAYTEST-1"
    assert sheet(client, "2027-04")["lines"] == []  # suggested, not linked: it is not payment evidence
    assert [l["kind"] for l in sheet(client, "2027-02")["lines"]] == ["reverse"]
    r = client.post(f"/api/bank-lines/{ln['id']}/link", json={"book_id": bid}, headers=ex)
    assert r.status_code == 200
    apr = sheet(client, "2027-04")
    assert [(l["kind"], l["payment_source"]) for l in apr["lines"]] == [("reclaim", "bank_line")]
    assert client.post(f"/api/bank-lines/{ln['id']}/link", json={"book_id": bid}, headers=ex).status_code == 409
    ev = [e for e in client.get("/api/audit", params={"object_type": "bank_line"}, headers=hdr(client, "approver@a.test")).json() if e["action"] == "bank_line.link"]
    assert ev[0]["role"] == "executive" and ev[0]["before"]["state"] == "Unverified lead"


def test_an_ambiguous_bank_line_gets_no_suggestion(client):
    add_invoice("PAYTEST-1")
    add_invoice("PAYTEST-2")
    ex = hdr(client, "executive@a.test")
    client.post("/api/bank-lines", json={"lines": [{"line_date": "2027-04-02", "amount": "1180.00", "narration": "NEFT supplier payment"}]}, headers=ex)
    assert client.get("/api/bank-lines", headers=ex).json()[0]["suggested_book_id"] is None


def test_the_supplier_unpaid_rule_uses_the_status_a_person_entered(client):
    add_invoice("PAYTEST-1", "2026-11-05", gstin="29BBBBB1111B1Z5")
    pay_in(client, [{"invoice_no": "PAYTEST-1", "paid_on": "2026-12-01", "amount": "1180"}])
    verify(client, "rule_37a_cutoff", {"month": 9, "day": 30})
    ex = hdr(client, "executive@a.test")
    assert sheet(client, "2027-09")["lines"] == []  # no status entered: not guessed
    assert client.put("/api/supplier-tax-status", json={"supplier_gstin": "29BBBBB1111B1Z5", "paid_on": None, "note": "Portal shows tax not paid"}, headers=ex).status_code == 200
    s = sheet(client, "2027-09")
    assert [(l["rule"], l["kind"], l["date"], l["amount"]) for l in s["lines"]] == [("rule_37a_cutoff", "reverse", "2027-09-30", "180.00")]
    client.put("/api/supplier-tax-status", json={"supplier_gstin": "29BBBBB1111B1Z5", "paid_on": "2027-11-05"}, headers=ex)
    assert [l["kind"] for l in sheet(client, "2027-11")["lines"]] == ["reclaim"]
    assert client.put("/api/supplier-tax-status", json={"supplier_gstin": "00NOBODY"}, headers=ex).status_code == 404


def test_an_invoice_reversed_under_both_rules_is_flagged_for_the_ca(client):
    add_invoice("PAYTEST-1", "2026-11-05", gstin="29BBBBB1111B1Z5")
    pay_in(client, [{"invoice_no": "PAYTEST-1", "paid_on": "2026-12-01", "amount": "100"}])
    verify(client, "rule_37_days", {"days": 300})
    verify(client, "rule_37a_cutoff", {"month": 9, "day": 30})
    client.put("/api/supplier-tax-status", json={"supplier_gstin": "29BBBBB1111B1Z5"}, headers=hdr(client, "executive@a.test"))
    both = [l for p in ("2027-09", "2027-10") for l in sheet(client, p)["lines"] if l["overlap"]]
    assert both and "CA decides" in both[0]["overlap"]


def test_payment_entry_reports_what_it_could_not_match(client):
    add_invoice("PAYTEST-1")
    r = pay_in(client, [{"invoice_no": "PAYTEST-1", "paid_on": "2026-12-01", "amount": "10"}, {"invoice_no": "NOPE-1", "paid_on": "2026-12-01", "amount": "10"}, {"invoice_no": "PAYTEST-1", "paid_on": "2026-12-01", "amount": "0"}]).json()
    assert r["added"] == 1 and len(r["unmatched"]) == 2


def test_the_synthetic_payments_are_labelled_replace_themselves_and_are_for_approver_or_ca(client):
    ap = hdr(client, "approver@a.test")
    mid = month(client, ap)
    assert client.post(f"/api/months/{mid}/payments/synthetic", headers=hdr(client, "executive@a.test")).status_code == 403
    a = client.post(f"/api/months/{mid}/payments/synthetic", headers=ap).json()["rows"]
    b = client.post(f"/api/months/{mid}/payments/synthetic", headers=ap).json()["rows"]
    assert a == b > 0
    with connect() as conn:
        assert conn.execute("select count(*) as n from payment where source <> 'synthetic'").fetchone()["n"] == 0


def test_another_tenant_cannot_see_the_worksheet_or_link_the_bank_line(client):
    add_invoice("PAYTEST-1")
    ex = hdr(client, "executive@a.test")
    mid = month(client, ex)
    b = hdr(client, "executive@b.test")
    assert client.get(f"/api/months/{mid}/payment-worksheet", headers=b).status_code == 404
    client.post("/api/bank-lines", json={"lines": [{"line_date": "2027-04-02", "amount": "1180.00", "narration": "x"}]}, headers=ex)
    lid = client.get("/api/bank-lines", headers=ex).json()[0]["id"]
    assert client.post(f"/api/bank-lines/{lid}/link", json={"book_id": 1}, headers=b).status_code == 404
    assert client.get("/api/bank-lines", headers=b).json() == []


def test_a_bad_period_is_refused(client):
    h = hdr(client, "executive@a.test")
    mid = month(client, h)
    for bad in ("2026-13", "next year", "2026-10"):
        assert client.get(f"/api/months/{mid}/payment-worksheet", params={"for_period": bad}, headers=h).status_code == 422
