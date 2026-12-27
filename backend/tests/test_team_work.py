"""A company with several people: a second person signs, small differences do not become work, months close, and the figures come out in Excel."""
import base64
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.db import connect
from app.intake import tally
from app.intake.read import Unreadable
from app.main import app
from app.gstin import make_gstin
from tests.test_owner import HEAD, P, PW, answer, bill, books, gst, inv, load_2b, new_owner, statement, view, workbook


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def hire(client, h, me, role):
    email = f"{role}.{me['email']}"
    r = client.post("/api/team", json={"email": email, "role": role}, headers=h)
    assert r.status_code == 200, r.text
    login = lambda pw: {"authorization": f"Bearer {client.post('/api/login', json={'email': email, 'password': pw}).json()['token']}"}  # noqa: E731
    once = r.json()["one_time_password"]
    him = login(once)
    assert client.get("/api/months", headers=him).status_code == 428  # nothing opens until they choose their own
    assert client.put("/api/password", json={"old": once, "new": PW + role}, headers=him).status_code == 200
    return login(PW + role), email, r.json()["user_id"]


def month(client, h, period=P):
    return next(m for m in client.get("/api/months", headers=h).json() if m["period"] == period)


def listed(client, h, period=P, **q):
    return client.get(f"/api/months/{month(client, h, period)['id']}/exceptions", params=q, headers=h).json()


def settle(client, h, items, how, note=""):
    return client.post("/api/work/settle", json={"items": [{"side": s, "id": i} for s, i in items], "resolution": how, "note": note}, headers=h)


def sign(client, h, period=P, **more):
    return client.post(f"/api/months/{month(client, h, period)['id']}/status", json={"status": "approved", **more}, headers=h)


def set_policy(client, h, **answers):
    r = client.put("/api/policy", json={"answers": answers, "reason": "test"}, headers=h)
    assert r.status_code == 200, r.text


# ---- people ----

def test_whoever_changed_the_month_cannot_sign_it_when_someone_else_can(client):
    h, me = new_owner(client)
    books(client, h, bill(1, "A1", 1000))
    load_2b(client, h, statement({1: [inv("A1", 1000)]}))
    assert month(client, h)["needs_other"] == []  # alone, the owner does both
    ap, email, uid = hire(client, h, me, "approver")
    assert month(client, h)["needs_other"] == [email]
    r = sign(client, h, confirm_open=True)
    assert r.status_code == 409 and email in r.json()["detail"]
    assert sign(client, ap).status_code == 200
    after = client.get("/api/audit", headers=h).json()[0]["after"]
    assert after["claimed"] == {"igst": "0.00", "cgst": "0.00", "sgst": "0.00"}  # nobody has answered what Supplier 1 sells


def test_the_owner_runs_the_team_and_a_removed_person_is_out_at_once(client):
    h, me = new_owner(client)
    ex, email, uid = hire(client, h, me, "executive")
    assert client.post("/api/team", json={"email": "x" + email, "role": "executive"}, headers=ex).status_code == 403
    assert client.post("/api/team", json={"email": email, "role": "ca"}, headers=h).status_code == 409
    assert client.put(f"/api/team/{uid}", json={"role": "approver"}, headers=h).status_code == 200
    assert client.get("/api/me", headers=ex).json()["role"] == "approver"
    assert client.delete(f"/api/team/{uid}", headers=h).status_code == 200
    assert client.get("/api/months", headers=ex).status_code == 401
    assert client.post("/api/login", json={"email": email, "password": PW + "executive"}).status_code == 401
    other, _ = new_owner(client)
    assert client.delete(f"/api/team/{uid}", headers=other).status_code == 404


def test_one_login_moves_between_gst_numbers_and_their_books_stay_apart(client):
    h, me = new_owner(client)
    books(client, h, bill(1, "A1", 1000))
    second = make_gstin("29", me["gstin"][2:12])
    r = client.post("/api/companies", json={"business": "Second", "gstin": second, "sells_exempt": False}, headers=h)
    assert r.status_code == 200, r.text
    h2 = {"authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/api/me", headers=h2).json()["gstin"] == second and client.get("/api/months", headers=h2).json() == []
    assert [c["period"] for c in client.get("/api/companies", headers=h2).json() if not c["current"]] == [P]
    assert client.get("/api/me", headers=h).json()["companies"] == 2
    stranger, _ = new_owner(client)
    assert client.post(f"/api/companies/{r.json()['id']}/open", headers=stranger).status_code == 404


# ---- small differences, policy ----

def test_the_companys_tolerance_decides_what_counts_as_the_same_amount(client):
    h, me = new_owner(client)
    books(client, h, bill(1, "A1", 1000), bill(2, "B1", 500))
    load_2b(client, h, statement({1: [{**inv("A1", 1000), "igst": 995}], 2: [inv("B1", 450)]}))
    answer(client, h, s1="business", s2="business")
    assert listed(client, h)["summary"]["mismatched"] == 2
    set_policy(client, h, value_tolerance_rupees=5)
    assert listed(client, h)["summary"]["mismatched"] == 1
    v = view(client, h)
    assert v["safe"] == "1445.00" and v["buckets"]["rounding"]["amount"] == "5.00" and v["buckets"]["not_available"]["amount"] == "0.00"
    assert client.put("/api/policy", json={"answers": {"value_tolerance_rupees": 5000}, "reason": "x"}, headers=h).status_code == 422


def test_policy_limits_who_decides_and_how_ledgers_and_ims_are_treated(client):
    h, me = new_owner(client)
    ex, *_ = hire(client, h, me, "executive")
    books(client, h, bill(1, "A1", 1000, "Diwali gifts", "x"), bill(2, "B1", 5))
    load_2b(client, h, statement({1: [inv("A1", 1000)]}))
    set_policy(client, h, approval_limit_rupees=1000, ledger_category_map={"Diwali gifts": "PERSONAL"}, ims_handling="review_all", vendor_handling={gst(2): "Call Ravi first"})
    assert view(client, h)["buckets"]["blocked"]["amount"] == "1000.00"  # no question asked
    row = listed(client, h)["items"][0]
    assert row["vendor_note"] == "Call Ravi first"
    assert settle(client, ex, [("book", row["id"])], "carry").status_code == 200  # 55 rupees
    books(client, h, bill(3, "C1", 700))
    big = next(i for i in listed(client, h)["items"] if i["invoice_no"] == "C1")
    assert settle(client, ex, [("book", big["id"])], "carry").status_code == 403
    assert settle(client, h, [("book", big["id"])], "carry").status_code == 200
    mid = month(client, h)["id"]
    ims = client.get(f"/api/months/{mid}/ims", headers=h).json()
    assert ims["bulk_allowed"] is False
    assert client.post(f"/api/months/{mid}/ims/bulk-accept", json={"portal_ids": [i["portal_id"] for i in ims["items"]]}, headers=h).status_code == 409


# ---- closing a month ----

def test_a_month_closes_clean_and_what_was_carried_shows_next_month_until_the_supplier_reports_it(client):
    h, me = new_owner(client)
    books(client, h, bill(1, "A1", 1000), bill(2, "B1", 500), bill(3, "C1", 300), bill(4, "D1", 200))
    load_2b(client, h, statement({1: [inv("A1", 1000)], 2: [inv("B1", 400)], 5: [inv("X9", 70)]}))
    answer(client, h, s1="business", s2="business", s3="business", s4="business")
    assert sign(client, h).status_code == 409
    by = {i["invoice_no"]: (i["side"], i["id"]) for i in listed(client, h)["items"]}
    assert settle(client, h, [by["C1"], by["B1"]], "accept").status_code == 409  # all or nothing
    assert settle(client, h, [by["D1"]], "not_claiming").status_code == 422  # must say why
    assert settle(client, h, [by["C1"]], "carry").status_code == 200
    assert settle(client, h, [by["B1"]], "accept").status_code == 200
    assert settle(client, h, [by["D1"]], "not_claiming", "personal").status_code == 200
    assert settle(client, h, [by["X9"]], "not_ours", "wrong GSTIN").status_code == 200
    e = listed(client, h)
    assert e["items"] == [] and e["open"] == 0 and e["summary"]["settled"] == 4 and len(listed(client, h, status="settled")["items"]) == 4
    v = view(client, h)
    b = {k: x["amount"] for k, x in v["buckets"].items()}
    assert v["safe"] == "1400.00" and b["carried"] == "300.00" and b["given_up"] == "300.00" and v["not_in_books"]["count"] == 0
    assert v["table4"]["4A5"]["igst"] == "1470.00" and v["table4"]["4B2"]["igst"] == "70.00" and v["table4"]["4C"]["igst"] == "1400.00"
    assert sign(client, h).status_code == 200  # nothing open, so nothing to confirm

    books(client, h, bill(1, "A2", 50, day="05-12-2026"), period="2026-12")
    dec = month(client, h, "2026-12")["id"]
    old = client.get(f"/api/months/{dec}/carried", headers=h).json()
    assert [i["invoice_no"] for i in old["items"]] == ["C1"] and old["tax"] == "300.00"
    load_2b(client, h, statement({3: [inv("C1", 300)], 4: [inv("D1", 200)]}, period="122026"), period="2026-12")
    assert client.get(f"/api/months/{dec}/carried", headers=h).json()["items"] == []
    v = view(client, h, "2026-12")
    assert v["safe"] == "300.00" and v["from_earlier_months"] == "300.00"  # D1 was given up, so it stays given up
    assert settle(client, h, [by["B1"]], "not_claiming", "late change").status_code == 409  # November is signed


def test_a_settled_difference_opens_again_when_the_amounts_change(client):
    h, _ = new_owner(client)
    books(client, h, bill(2, "B1", 500))
    load_2b(client, h, statement({2: [inv("B1", 400)]}))
    row = listed(client, h)["items"][0]
    settle(client, h, [("book", row["id"])], "carry")
    assert sign(client, h, confirm_open=True).status_code == 200
    books(client, h, bill(2, "B2", 5, day="05-12-2026"), period="2026-12")
    old = client.get(f"/api/months/{month(client, h, '2026-12')['id']}/carried", headers=h).json()
    assert old["tax"] == "100.00"  # only the part the supplier has not reported
    client.post(f"/api/months/{month(client, h)['id']}/status", json={"status": "open"}, headers=h)
    settle(client, h, [("book", row["id"])], "accept")
    assert listed(client, h)["open"] == 0
    load_2b(client, h, statement({2: [inv("B1", 300)]}))
    assert listed(client, h)["open"] == 1


def test_work_can_be_handed_over_with_a_date_and_a_comment(client):
    h, me = new_owner(client)
    ex, email, uid = hire(client, h, me, "executive")
    books(client, h, bill(2, "B1", 500))
    load_2b(client, h, statement({1: [inv("A1", 10)]}))
    row = next(i for i in listed(client, h)["items"] if i["invoice_no"] == "B1")
    url = f"/api/work/book/{row['id']}"
    assert client.put(url, json={"assignee": uid, "due_on": "2020-01-01", "comment": "Call them"}, headers=h).status_code == 200
    mine = client.get("/api/work/mine", headers=ex).json()
    assert [(m["invoice_no"], m["late"]) for m in mine] == [("B1", True)] and client.get("/api/work/mine", headers=h).json() == []
    row = next(i for i in listed(client, ex)["items"] if i["invoice_no"] == "B1")
    assert row["assignee_email"] == email and row["comments"][0]["body"] == "Call them"
    stranger, _ = new_owner(client)
    assert client.put(url, json={"comment": "hi"}, headers=stranger).status_code == 404
    assert client.put(url, json={"assignee": 1}, headers=h).status_code == 422
    settle(client, ex, [("book", row["id"])], "not_claiming", "lost bill")
    assert client.get("/api/work/mine", headers=ex).json() == []


def test_plain_pairs_are_confirmed_together_and_doubtful_ones_are_not(client):
    h, _ = new_owner(client)
    books(client, h, bill(1, "INV/2026-27/0101", 1000), bill(2, "INV/2026-27/0202", 500))
    load_2b(client, h, statement({1: [inv("INV-101", 1000)], 2: [inv("INV-202", 900)]}))
    mid = month(client, h)["id"]
    items = client.get(f"/api/months/{mid}/review-queue", headers=h).json()["items"]
    plain = [i["id"] for i in items if i["plain"]]
    assert len(plain) == 1
    assert client.post(f"/api/months/{mid}/proposals/confirm", json={"ids": [i["id"] for i in items] + [10**9]}, headers=h).status_code == 409
    assert client.post(f"/api/months/{mid}/proposals/confirm", json={"ids": plain}, headers=h).json() == {"confirmed": 1, "above_limit": 0}
    assert listed(client, h)["summary"]["reconciled"] == 1


# ---- what comes in ----

def test_the_same_bills_loaded_again_never_count_twice(client):
    h, _ = new_owner(client)
    no_gstin = "Corner Shop,,CS-1,05-11-2026,100,0,0,0,100,Tea,tea\n"
    books(client, h, bill(1, "INV/0101", 1000), no_gstin)
    text = HEAD + "\n" + bill(1, "INV/0101", 1000) + no_gstin
    r = client.post("/api/intake/commit", json={"name": "again.csv", "period": P, "text": text}, headers=h)
    assert r.status_code == 409 and "already in your books" in r.json()["detail"]
    r = books(client, h, bill(1, "INV-101", 1000), bill(2, "B1", 5))  # written differently, same amount
    assert (r["clean"], r["review"], r["already"]) == (1, 1, 1)
    assert client.post("/api/intake/reject-known", headers=h).json() == {"rejected": 1}
    r = books(client, h, bill(1, "INV/0101", 900, day="05-04-2027"), period="2027-04")  # numbers start again in April
    assert r["already"] == 0


def test_credit_notes_from_the_books_come_off_once(client):
    h, _ = new_owner(client)
    head = HEAD.replace("narration", "narration,voucher type")
    rows = [bill(1, "A1", 1000).strip() + ",Purchase\n", bill(1, "CN1", 100).strip() + ",Debit Note\n", bill(1, "CN2", 40).strip() + ",Debit Note\n",
            f"Supplier 1,{gst(1)},CN3,05-11-2026,-70,-7,0,0,-77,Purchases,return,\n"]
    r = client.post("/api/intake/commit", json={"name": "b.csv", "period": P, "text": head + "".join(rows)}, headers=h)
    assert r.json()["clean"] == 4, r.text
    load_2b(client, h, statement({1: [inv("A1", 1000)]}, notes={1: [{"ntnum": n, "typ": "C", "dt": "05-11-2026", "itcavl": "Y", "txval": t * 10, "igst": t, "cgst": 0, "sgst": 0, "val": t * 11} for n, t in (("CN1", 100), ("CN9", 20))]}))
    answer(client, h, s1="business")
    v = view(client, h)
    assert v["credit_notes"] == {"count": 4, "amount": "167.00"} and v["safe"] == "833.00" and v["in_books"] == "1000.00"


VOUCHER = """<VOUCHER VCHTYPE="{kind}"><DATE>20261107</DATE><VOUCHERTYPENAME>{kind}</VOUCHERTYPENAME><VOUCHERNUMBER>7</VOUCHERNUMBER><REFERENCE>{no}</REFERENCE><REFERENCEDATE>20261105</REFERENCEDATE>
<PARTYLEDGERNAME>Asha &amp; Co</PARTYLEDGERNAME><PARTYGSTIN>{gstin}</PARTYGSTIN><NARRATION>steel&#4;</NARRATION><ISCANCELLED>{gone}</ISCANCELLED>
<LEDGERENTRIES.LIST><LEDGERNAME>Asha &amp; Co</LEDGERNAME><AMOUNT>{s}1180.00</AMOUNT></LEDGERENTRIES.LIST>
<LEDGERENTRIES.LIST><LEDGERNAME>Input CGST 9%</LEDGERNAME><AMOUNT>-90.00</AMOUNT></LEDGERENTRIES.LIST><LEDGERENTRIES.LIST><LEDGERNAME>Input SGST 9%</LEDGERNAME><AMOUNT>-90.00</AMOUNT></LEDGERENTRIES.LIST>
<ALLINVENTORYENTRIES.LIST><ACCOUNTINGALLOCATIONS.LIST><LEDGERNAME>Purchase of steel</LEDGERNAME><AMOUNT>-1000.00</AMOUNT></ACCOUNTINGALLOCATIONS.LIST></ALLINVENTORYENTRIES.LIST></VOUCHER>"""


def test_a_tally_file_is_read_without_choosing_columns(client):
    v = lambda **k: VOUCHER.format(**{"kind": "Purchase", "no": "T1", "gone": "No", "gstin": gst(1), "s": "", **k})  # noqa: E731
    xml = "<ENVELOPE><BODY>" + v() + v(no="T2", gone="Yes") + v(kind="Debit Note", no="T3") + v(kind="Sales", no="S1") + v(kind="Purchase Order", no="O1") + "</BODY></ENVELOPE>"
    h, _ = new_owner(client)
    r = client.post("/api/intake/commit", json={"name": "DayBook.xml", "period": P, "base64": base64.b64encode(xml.encode("utf-16")).decode()}, headers=h)
    assert r.status_code == 200 and (r.json()["clean"], r.json()["review"]) == (2, 0), r.text
    with connect() as conn:
        got = conn.execute("select supplier_name, invoice_no, invoice_date::text, taxable, cgst, sgst, total, ledger, doc_type from book_record order by id desc limit 2").fetchall()
    assert [tuple(g.values()) for g in got][::-1] == [("Asha & Co", n, "2026-11-05", Decimal(1000), Decimal(90), Decimal(90), Decimal(1180), "Purchase of steel", t) for n, t in (("T1", "invoice"), ("T3", "credit_note"))]
    for bad in ("<!DOCTYPE x><ENVELOPE/>", "<ENVELOPE></ENVELOPE>", "<ENVELOPE>"):
        with pytest.raises(Unreadable):
            tally.rows(bad.encode())


def test_a_tally_purchase_register_in_excel_adds_up_its_tax_columns(client):
    h, _ = new_owner(client)
    head = ["Date", "Particulars", "Voucher Type", "Voucher No.", "Supplier Invoice No.", "Supplier Invoice Date", "GSTIN/UIN", "Taxable Value", "Input CGST 9%", "Input CGST 14%", "Input SGST 9%", "Input SGST 14%", "CGST Rate", "Gross Total"]
    grid = [["My Shop"], ["Purchase Register"], head, ["07-11-2026", "Asha", "Purchase", "7", "T1", "05-11-2026", gst(1), "1500", "45", "140", "45", "140", "9", "1870"], ["Grand Total", "", "", "", "", "", "", "1500", "45", "140", "45", "140", "", "1870"]]
    got = client.post("/api/intake/preview", json={"name": "r.xlsx", "period": P, "base64": workbook({"Purchase Register": grid})}, headers=h).json()
    f = {c["header"]: c["field"] for c in got["columns"]}
    assert f["Input CGST 9%"] == f["Input CGST 14%"] == "cgst" and f["Supplier Invoice No."] == "invoice_no" and f["Voucher No."] is None and f["CGST Rate"] is None
    f |= {"Particulars": "supplier_name", "Gross Total": "total", "CGST Rate": None}
    f = {k: x or "ignore" for k, x in f.items()}
    assert client.put("/api/intake/mapping", json={"columns": f}, headers=h).status_code == 200
    r = client.post("/api/intake/commit", json={"name": "r.xlsx", "period": P, "base64": workbook({"Purchase Register": grid})}, headers=h)
    assert r.status_code == 200 and (r.json()["clean"], r.json()["review"]) == (1, 0), r.text
    load_2b(client, h, statement({1: [{**inv("T1", 370), "txval": 1500, "igst": 0, "cgst": 185, "sgst": 185}]}))
    assert listed(client, h)["summary"]["reconciled"] == 1
    # a plain list whose only date is called "Date": asked once, and the register still uses the supplier's own date afterwards
    plain = {"name": "p.csv", "period": P, "text": f"Supplier name,GSTIN,Invoice no,Date,Taxable value,CGST,SGST\nAsha,{gst(1)},T9,04-11-2026,100,9,9\n"}
    look = lambda body: {c["header"]: (c["field"], c["how"]) for c in client.post("/api/intake/preview", json=body, headers=h).json()["columns"]}  # noqa: E731
    assert look(plain)["Date"] == ("invoice_date", "words")
    assert client.put("/api/intake/mapping", json={"columns": {"Date": "invoice_date"}}, headers=h).status_code == 200
    assert client.post("/api/intake/commit", json=plain, headers=h).json()["clean"] == 1
    again = look({"name": "r.xlsx", "period": P, "base64": workbook({"Purchase Register": grid})})
    assert again["Date"][0] is None and again["Supplier Invoice Date"][0] == "invoice_date"


def test_a_payments_list_loads_once(client):
    h, _ = new_owner(client)
    books(client, h, bill(1, "A1", 1000))
    body = {"name": "p.csv", "text": f"Bill no,GSTIN,Bill date,Payment date,Amount paid\nA1,{gst(1)},05-11-2026,20-11-2026,\"5,000\"\nA1,{gst(1)},05-11-2026,soon,5\nZZ,,05-11-2026,20-11-2026,5\n"}
    r = client.post("/api/payments/file", json=body, headers=h).json()
    assert (r["added"], r["already"], len(r["unmatched"])) == (1, 0, 2)
    r = client.post("/api/payments/file", json=body, headers=h).json()
    assert (r["added"], r["already"]) == (0, 1)
    assert client.post("/api/payments/file", json={"name": "p.csv", "text": "a,b,c\n1,2,3\n"}, headers=h).status_code == 422


# ---- what comes out ----

def test_the_excel_file_holds_the_return_figures_and_every_bill(client):
    h, me = new_owner(client)
    books(client, h, bill(1, "A1", 1000, narration="=HYPERLINK(1)"), bill(2, "=1+1", 500), bill(3, "C1", 300))
    load_2b(client, h, statement({1: [inv("A1", 1000)], 2: [inv("=1+1", 400)], 6: [inv("F1", 70)]}))
    answer(client, h, s1="business", s2="business", s3="business")
    r = client.get(f"/api/months/{month(client, h)['id']}/export.xlsx", headers=h)
    assert r.status_code == 200 and "2026-11" in r.headers["content-disposition"]
    from app.intake.read import sheets
    tabs = sheets(r.content)
    top = {row[0]: row[2:5] for row in tabs["GSTR-3B figures"] if row and str(row[0]).startswith("4(")}
    assert top["4(C)"] == ["1400.00", "0.00", "0.00"] and top["4(A)(5)"][0] == "1470.00" and top["4(B)(2)"][0] == "70.00"
    assert {row[3] for row in tabs["Bills"][1:]} == {"A1", "=1+1", "C1"} and tabs["Not in books"][1][2] == "F1"
    stranger, _ = new_owner(client)
    assert client.get(f"/api/months/{month(client, h)['id']}/export.xlsx", headers=stranger).status_code == 404


def test_payment_dates_follow_the_file_and_an_unclear_one_is_not_guessed(client):
    h, _ = new_owner(client)
    books(client, h, bill(1, "A1", 1000), bill(2, "B1", 1000))
    load = lambda *days: client.post("/api/payments/file", json={"name": "p.csv", "text": "Bill no,Payment date,Amount paid\n" + "".join(f"{no},{d},500\n" for no, d in zip(("A1", "B1"), days))}, headers=h).json()
    assert load("11/06/2025", "11/25/2025")["added"] == 2
    with connect() as conn:
        got = conn.execute("select p.paid_on::text as d from payment p join book_record b on b.id = p.book_id where b.tenant_id = (select max(id) from tenant) order by 1").fetchall()
    assert [g["d"] for g in got] == ["2025-11-06", "2025-11-25"]
    r = load("25/11/2024", "01/02/2024")  # settled by the first line
    assert r["added"] == 2 and r["unmatched"] == []
    r = load("02/01/2024")  # alone it could be either
    assert r["added"] == 0 and "2024-01-02 or 2024-02-01" in r["unmatched"][0]["why"]
