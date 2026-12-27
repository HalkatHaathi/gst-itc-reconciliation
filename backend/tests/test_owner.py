"""A business owner with no CA: sign up, load bills and the GSTR-2B, answer plain questions, read one rupee figure."""
import base64
import io
import json
import uuid
import zipfile
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.explain.router import settle
from app.gstin import make_gstin
from app.intake import gstr2b
from app.leakage import guard
from app.intake.read import Unreadable
from app.main import app
from app.match.exact import Rec, pair
from app.owner import BUCKETS
from app.rules import table
from app.slots import guard as net, llm

PW = "a long enough password"
P = "2026-11"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def gst(n: int) -> str:
    return make_gstin("27", f"AAAAA{n:04d}A")


def new_owner(client, **kw):
    u = uuid.uuid4().int
    pan = "".join(chr(65 + (u >> (5 * i)) % 26) for i in range(5)) + f"{u % 10000:04d}K"
    body = {"business": f"Shop {u % 10**9}", "gstin": make_gstin("27", pan), "email": f"o{u % 10**12}@shop.test", "password": PW, "sells_exempt": False, **kw}
    r = client.post("/api/signup", json=body)
    assert r.status_code == 200, r.text
    return {"authorization": f"Bearer {r.json()['token']}"}, body


HEAD = "supplier name,gstin,invoice no,date,taxable value,igst,cgst,sgst,total,ledger,narration\n"


def bill(n, no, tax, ledger="Purchases", narration="steel rods raw material", day="05-11-2026"):
    return f"Supplier {n},{gst(n)},{no},{day},{tax * 10},{tax},0,0,{tax * 11},{ledger},{narration}\n"


def books(client, h, *lines, period=P):
    r = client.post("/api/intake/commit", json={"name": "b.csv", "period": period, "text": HEAD + "".join(lines)}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def inv(no, tax, itc="Y", day="05-11-2026"):
    return {"inum": no, "dt": day, "itcavl": itc, "txval": tax * 10, "igst": tax, "cgst": 0, "sgst": 0, "val": tax * 11}


def statement(by: dict, gstin=None, period="112026", notes=None):
    doc = {"b2b": [{"ctin": gst(n), "trdnm": f"Supplier {n}", "supfildt": "11-12-2026", "inv": i} for n, i in by.items()]}
    if notes:
        doc["cdnr"] = [{"ctin": gst(n), "trdnm": f"Supplier {n}", "supfildt": "11-12-2026", "nt": i} for n, i in notes.items()]
    return json.dumps({"data": {"gstin": gstin, "rtnprd": period, "docdata": doc}})


def load_2b(client, h, text, period=P, name="2b.json"):
    return client.post("/api/intake/gstr2b", json={"name": name, "period": period, "text": text}, headers=h)


def view(client, h, period=P):
    mid = next(m["id"] for m in client.get("/api/months", headers=h).json() if m["period"] == period)
    r = client.get(f"/api/months/{mid}/owner", headers=h)
    assert r.status_code == 200, r.text
    v = r.json()
    # every rupee in the books is in exactly one place
    assert not v["compared"] or sum((Decimal(v["buckets"][b]["amount"]) for b in BUCKETS if b != "claim"), Decimal(v["claim_before_credit_notes"])) - Decimal(v["from_earlier_months"]) == Decimal(v["in_books"])
    return v


def answer(client, h, **by):
    r = client.put("/api/owner/answers", json={"answers": {gst(int(k[1:])): v for k, v in by.items()}}, headers=h)
    assert r.status_code == 200, r.text


# ---- the journey ----

def test_an_owner_goes_from_sign_up_to_one_rupee_figure(client):
    h, me = new_owner(client)
    assert client.get("/api/me", headers=h).json()["role"] == "owner"
    assert books(client, h, bill(1, "A1", 1000), bill(2, "B1", 500), bill(3, "C1", 300, "Staff Welfare", "lunch catering for staff"), bill(4, "D1", 200), bill(5, "E1", 100))["clean"] == 5
    v = view(client, h)
    assert v["safe"] is None and v["has_2b"] is False  # no figure is made up without the portal statement
    mid = v["id"]
    r = client.post(f"/api/months/{mid}/status", json={"status": "approved"}, headers=h)
    assert r.status_code == 409 and "GSTR-2B" in r.text

    r = load_2b(client, h, statement({1: [inv("A1", 1000)], 2: [inv("B1", 400)], 3: [inv("C1", 300)], 5: [inv("E1", 100, "N")], 6: [inv("F1", 70)]}, me["gstin"]))
    assert r.status_code == 200 and r.json()["loaded"] == 5
    v = view(client, h)  # matching ran by itself
    assert v["safe"] == "0.00" and v["buckets"]["answer"]["amount"] == "1700.00"  # nothing is safe until the owner has answered
    q = {x["supplier_name"]: x for x in v["questions"]}
    assert v["questions"][0]["supplier_name"] == "Supplier 3" and "staff" in q["Supplier 3"]["question"] and q["Supplier 1"]["question"] is None

    answer(client, h, s1="business", s2="business", s3="FOOD_BEVERAGE")
    v = view(client, h)
    b = {k: x["amount"] for k, x in v["buckets"].items()}
    assert v["safe"] == "1400.00" and v["questions"] == []
    assert (b["blocked"], b["differs"], b["missing"], b["not_available"]) == ("300.00", "100.00", "200.00", "100.00")
    assert v["not_in_books"]["amount"] == "70.00"
    assert v["buckets"]["missing"]["items"][0]["claim_by"] == "2027-11-30"
    assert {r["state"] for r in v["rules"]} == {"Standard rule"}
    assert client.post(f"/api/months/{mid}/status", json={"status": "approved", "confirm_open": True}, headers=h).status_code == 200
    last = client.get("/api/audit", headers=h).json()[0]
    assert last["action"] == "month.status" and last["role"] == "owner" and last["actor_email"] == me["email"]


def test_answers_are_remembered_and_not_sure_or_tax_free_sales_go_to_a_ca(client):
    h, me = new_owner(client)
    books(client, h, bill(1, "A1", 1000), bill(2, "B1", 500))
    load_2b(client, h, statement({1: [inv("A1", 1000)], 2: [inv("B1", 500)]}))
    answer(client, h, s1="business", s2="ask_ca")
    v = view(client, h)
    assert v["safe"] == "1000.00" and v["buckets"]["ask_ca"]["amount"] == "500.00"
    books(client, h, bill(1, "A2", 50, day="05-12-2026"), period="2026-12")
    load_2b(client, h, statement({1: [inv("A2", 50, day="05-12-2026")]}, period="122026"), period="2026-12")
    v = view(client, h, "2026-12")
    assert v["safe"] == "50.00" and v["questions"] == []  # asked once
    client.put("/api/owner/business", json={"sells_exempt": True}, headers=h)
    v = view(client, h)
    assert v["safe"] == "0.00" and v["buckets"]["ask_ca"]["amount"] == "1500.00"


def test_credit_notes_come_off_and_a_bill_that_arrives_a_month_late_is_claimed_once(client):
    h, _ = new_owner(client)
    books(client, h, bill(1, "A1", 1000), bill(2, "B1", 500))
    load_2b(client, h, statement({1: [inv("A1", 1000)]}, notes={1: [{"ntnum": "CN1", "dt": "20-11-2026", "typ": "C", "itcavl": "Y", "txval": 1000, "igst": 100, "cgst": 0, "sgst": 0}]}))
    answer(client, h, s1="business", s2="business")
    v = view(client, h)
    assert v["safe"] == "900.00" and v["credit_notes"] == {"count": 1, "amount": "100.00"} and v["buckets"]["missing"]["amount"] == "500.00"
    load_2b(client, h, statement({2: [inv("B1", 500)]}, period="122026"), period="2026-12")
    nov, dec = view(client, h), view(client, h, "2026-12")
    assert nov["safe"] == "900.00" and nov["buckets"]["other_month"]["amount"] == "500.00"
    assert dec["safe"] == "500.00" and dec["from_earlier_months"] == "500.00"


def test_a_bill_past_its_last_date_is_not_safe(client):
    h, _ = new_owner(client)
    books(client, h, bill(1, "OLD", 1000, day="13-02-2026"), bill(1, "NEW", 100))
    load_2b(client, h, statement({1: [inv("OLD", 1000, day="13-02-2026"), inv("NEW", 100)]}))
    answer(client, h, s1="business")
    v = view(client, h)
    assert v["safe"] == "100.00" and v["buckets"]["too_late"]["amount"] == "1000.00"


def test_the_wrong_kind_of_tax_is_not_safe_and_the_figure_is_split_the_way_the_return_asks(client):
    h, _ = new_owner(client)
    books(client, h, bill(1, "A1", 1000), bill(1, "A2", 200))
    split = {**inv("A2", 200), "igst": 0, "cgst": 100, "sgst": 100}
    load_2b(client, h, statement({1: [inv("A1", 1000), split]}))
    answer(client, h, s1="business")
    v = view(client, h)
    assert v["safe_by_tax"] == {"igst": "1000.00", "cgst": "0.00", "sgst": "0.00"} and v["buckets"]["differs"]["amount"] == "200.00"


def test_a_likely_match_is_not_also_counted_as_a_missing_bill(client):
    h, _ = new_owner(client)
    books(client, h, bill(1, "A1", 1000), bill(2, "LH-0031", 270))
    load_2b(client, h, statement({1: [inv("A1", 1000)], 2: [inv("LH-31", 270)], 3: [inv("U1", 90)]}))
    v = view(client, h)
    assert v["buckets"]["confirm_pair"]["amount"] == "270.00" and v["not_in_books"]["count"] == 1 and v["not_in_books"]["amount"] == "90.00"


# ---- sign up ----

def test_sign_up_refuses_what_it_cannot_use(client):
    _, me = new_owner(client)
    ok = {**me, "gstin": gst(77), "email": "x77@shop.test"}
    for bad, code in (({"gstin": "27AAAAA0001A1Z0"}, 422), ({"password": "short"}, 422), ({"email": "nobody"}, 422), ({"email": me["email"].upper()}, 409), ({"gstin": me["gstin"]}, 409)):
        assert client.post("/api/signup", json={**ok, **bad}).status_code == code, bad
    r = client.post("/api/login", json={"email": me["email"].upper(), "password": PW})
    assert r.status_code == 200


def test_two_owners_never_see_each_other(client):
    a, _ = new_owner(client)
    b, _ = new_owner(client)
    books(client, a, bill(1, "A1", 1000))
    mid = client.get("/api/months", headers=a).json()[0]["id"]
    assert client.get("/api/months", headers=b).json() == [] and client.get(f"/api/months/{mid}/owner", headers=b).status_code == 404
    assert client.put("/api/owner/answers", json={"answers": {gst(1): "business"}}, headers=b).status_code == 422


def test_an_owner_does_the_teams_work_but_not_the_cas(client):
    h, _ = new_owner(client)
    rid = client.get("/api/rules", headers=h).json()[0]["id"]
    assert client.post(f"/api/rules/{rid}/resolve", json={"outcome": "rejected"}, headers=h).status_code == 403
    assert client.get("/api/audit", headers=h).status_code == 200


def test_a_composition_dealer_is_told_there_is_nothing_to_claim(client):
    h, _ = new_owner(client, registration="composition")
    r = load_2b(client, h, statement({1: [inv("A1", 10)]}))
    assert r.status_code == 409 and "composition" in r.text


# ---- rules belong to a company ----

def test_a_cas_decision_changes_only_their_own_company(client):
    login = lambda e: {"authorization": "Bearer " + client.post("/api/login", json={"email": e, "password": DEV_PASSWORD}).json()["token"]}
    a, b = login("ca@a.test"), login("ca@b.test")
    pick = lambda h: next(r for r in client.get("/api/rules", headers=h).json() if r["key"] == "section_16_4_deadline")
    try:
        r = client.post(f"/api/rules/{pick(a)['id']}/resolve", json={"outcome": "revised", "source_checked": "test", "new_value": {"month": 9, "day": 1}}, headers=a)
        assert r.status_code == 200
        assert pick(a)["state"] == "Verified" and pick(a)["value"] == {"month": 9, "day": 1}
        assert pick(b)["state"] == "Standard rule" and pick(b)["value"] == {"month": 11, "day": 30}
        with connect() as conn:
            table.seed(conn)  # a restart must not undo it
        assert pick(a)["state"] == "Verified"
        assert client.post(f"/api/rules/{pick(a)['id']}/resolve", json={"outcome": "rejected"}, headers=b).status_code == 404
    finally:
        with connect() as conn:
            conn.execute("delete from rule where tenant_id is not null")


# ---- the GSTR-2B file ----

def test_a_newer_2b_replaces_the_old_one_and_keeps_what_did_not_change(client):
    h, _ = new_owner(client)
    load_2b(client, h, statement({1: [inv("A1", 1000), inv("A2", 10)]}))
    with connect() as conn:
        one = conn.execute("select max(id) as id from portal_record where invoice_no = 'A1'").fetchone()["id"]
    r = load_2b(client, h, statement({1: [inv("A1", 900)]}))
    assert r.json()["loaded"] == 1 and r.json()["removed"] == 1
    with connect() as conn:
        assert conn.execute("select igst from portal_record where id = %s", (one,)).fetchone()["igst"] == 900


def test_a_2b_for_another_month_or_business_or_not_a_2b_is_refused(client):
    h, me = new_owner(client)
    assert "2026-10" in load_2b(client, h, statement({1: [inv("A1", 1)]}, period="102026")).json()["detail"]
    assert load_2b(client, h, statement({1: [inv("A1", 1)]}, gstin=gst(9))).status_code == 422
    for junk in ("{}", "[]", "not json", '{"data": {"docdata": {}}}', '{"docdata": {"b2b": 5}}', '{"docdata": {"b2b": [{"ctin": "x", "inv": [{}]}]}}'):
        assert load_2b(client, h, junk).status_code == 422, junk


def test_amounts_on_items_are_added_and_changes_to_old_invoices_are_counted_not_loaded():
    doc = {"docdata": {"b2b": [{"ctin": gst(1), "trdnm": "S", "inv": [{"inum": "A", "dt": "01-11-2026", "itcavl": "Y", "items": [{"txval": 100, "igst": 5}, {"txval": 100, "igst": 18}]}]}], "b2ba": [{}, {}], "impg": [{}]}}
    got = gstr2b.parse("x.json", json.dumps(doc), None)
    assert got["records"][0]["igst"] == 23 and got["records"][0]["taxable"] == 200
    assert sum(got["skipped"].values()) == 3


def workbook(tabs: dict) -> str:
    col = lambda i: chr(65 + i)
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {ns} xmlns:r="{rel}"><sheets>' + "".join(f'<sheet name="{n}" sheetId="{i}" r:id="r{i}"/>' for i, n in enumerate(tabs, 1)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(f'<Relationship Id="r{i}" Type="x" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(tabs) + 1)) + "</Relationships>")
        for i, rows in enumerate(tabs.values(), 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", f"<worksheet {ns}><sheetData>" + "".join(
                f'<row r="{r}">' + "".join(f'<c r="{col(c)}{r}" t="inlineStr"><is><t>{v}</t></is></c>' for c, v in enumerate(row) if v != "") + "</row>" for r, row in enumerate(rows, 1)) + "</sheetData></worksheet>")
    return base64.b64encode(buf.getvalue()).decode()


TOP = ["GSTIN of supplier", "Trade/Legal name", "Invoice Details", "", "", "", "Place of supply", "Rate(%)", "Taxable Value (₹)", "Tax Amount", "", "", "", "GSTR-1/IFF/GSTR-5 Period", "GSTR-1/IFF/GSTR-5 Filing Date", "ITC Availability"]
SUB = ["", "", "Invoice number", "Invoice type", "Invoice Date", "Invoice Value(₹)", "", "", "", "Integrated Tax(₹)", "Central Tax(₹)", "State/UT Tax(₹)", "Cess(₹)"]


def test_the_excel_copy_is_read_by_its_headings_over_two_rows_and_rates_are_added():
    line = lambda no, rate, tv, tax: [gst(1), "S One", no, "Regular", "05/11/2026", "1180", "MH", rate, tv, tax, "0", "0", "0", "Nov'26", "11/12/2026", "Yes"]
    f = workbook({"Read me": [["help"]], "B2B": [["Goods and Services Tax - GSTR-2B"], [], TOP, SUB, line("A1", "5", "100", "5"), line("A1", "18", "100", "18"), line("A2", "18", "1,000.00", "180")]})
    got = gstr2b.parse("2b.xlsx", None, f)["records"]
    assert [(r["invoice_no"], r["taxable"], r["igst"], r["itc_available"]) for r in got] == [("A1", 200, 23, "Y"), ("A2", 1000, 180, "Y")]
    assert got[0]["supplier_filing_date"].isoformat() == "2026-12-11"
    with pytest.raises(Unreadable):
        gstr2b.parse("2b.xlsx", None, workbook({"Sheet1": [["a"]]}))


# ---- smaller promises ----

def test_a_column_marked_not_needed_stays_out_and_the_other_columns_still_load(client):
    h, _ = new_owner(client)
    text = HEAD.strip().replace("ledger", "expense account") + "\n" + bill(1, "A1", 1000)
    f = {"name": "b.csv", "period": P, "text": text}
    assert client.post("/api/intake/commit", json=f, headers=h).status_code == 409  # a guess waits for a person
    assert client.put("/api/intake/mapping", json={"columns": {"expense account": "ignore", "narration": "ignore"}}, headers=h).status_code == 200
    look = client.post("/api/intake/preview", json=f, headers=h).json()["columns"]
    assert {c["header"]: c["field"] for c in look}["expense account"] is None
    assert client.post("/api/intake/commit", json=f, headers=h).json()["clean"] == 1



def test_the_same_bill_in_an_edited_copy_of_the_file_waits_for_a_person(client):
    h, _ = new_owner(client)
    books(client, h, bill(1, "A1", 1000))
    r = books(client, h, bill(1, "A1", 1000), bill(1, "A2", 10))
    assert (r["clean"], r["review"]) == (1, 1)
    assert client.get("/api/intake/review", headers=h).json()[0]["flags"] == ["already_in_books"]


def test_an_amount_too_large_to_store_waits_for_a_person_instead_of_failing(client):
    h, _ = new_owner(client)
    assert books(client, h, bill(1, "BIG", 10**12))["review"] == 1


def test_a_one_rupee_rounding_difference_is_a_match_and_more_is_not():
    from datetime import date
    rec = lambda side, igst: Rec(1, side, P, "invoice", gst(1), "A", date(2026, 11, 1), Decimal(1000), Decimal(igst), Decimal(0), Decimal(0))
    assert pair(rec("book", "180.40"), rec("portal", "180")).status == "reconciled"
    assert pair(rec("book", "181.01"), rec("portal", "180")).status == "mismatched"


def test_a_supplier_is_not_called_late_without_a_source():
    assert settle("SUP_LATE_FILING", 0.97, "only_in_books", False, "in_2b", False)[0] == "UNKNOWN"
    assert settle("SUP_LATE_FILING", 0.97, "only_in_books", False, "absent", False)[0] == "UNKNOWN"
    assert settle("SUP_LATE_FILING", 0.97, "only_in_books", False, "not_filed", False)[0] == "SUP_LATE_FILING"
    assert settle("SUP_LATE_FILING", 0.97, "only_in_books", True, "absent", False)[0] == "INV_DUPLICATE"


def test_the_apps_own_ai_key_works_for_a_company_with_none_and_stops_at_the_daily_limit(client, monkeypatch):
    h, _ = new_owner(client)
    with connect() as conn:
        t = conn.execute("select max(tenant_id) as t from app_user where role = 'owner'").fetchone()["t"]
        with pytest.raises(llm.SlotUnavailable):
            llm.complete(conn, t, "small", [{"role": "user", "content": "x"}], "test")
        seen = []
        monkeypatch.setattr(net, "check_url", lambda u: None)
        monkeypatch.setattr(llm, "TRANSPORT", httpx.MockTransport(lambda q: (seen.append(q), httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]}))[1]))
        for k, v in {"APP_AI_KEY": "app-key-123", "APP_AI_MODEL": "m", "APP_AI_DAILY_CALLS": "2"}.items():
            monkeypatch.setenv(k, v)
        for _ in range(2):
            assert llm.complete(conn, t, "small", [{"role": "user", "content": "x"}], "test")["text"] == "hi"
        assert seen[0].headers["authorization"] == "Bearer app-key-123"
        with pytest.raises(llm.SlotUnavailable, match="daily limit"):
            llm.complete(conn, t, "small", [{"role": "user", "content": "x"}], "test")
        with pytest.raises(llm.SlotUnavailable):
            llm.complete(conn, t, "strong", [{"role": "user", "content": "x"}], "test")  # no strong model named


def test_a_pdf_bill_is_read_from_its_text_and_an_invented_value_goes_to_a_person(client, monkeypatch):
    from app.intake import photo_api
    h, _ = new_owner(client)
    text = f"TAX INVOICE Supplier One GSTIN {gst(1)} Invoice INV-9 Date 05-11-2026 Taxable 1,000.00 IGST 180.00 Total 1,180.00"
    good = {"supplier_name": "Supplier One", "supplier_gstin": gst(1), "invoice_no": "INV-9", "invoice_date": "05-11-2026", "taxable": "1000.00", "igst": "180.00", "cgst": None, "sgst": None, "total": "1180.00"}
    reply = lambda f: lambda *a, **k: {"text": json.dumps({**{k: {"value": v, "confidence": .99, "page": 1, "bbox": None} for k, v in f.items()}, "document_type": "tax_invoice"}), "model_version": "m"}
    monkeypatch.setattr(photo_api, "_pdf_text", lambda d: text)
    send = lambda n: client.post("/api/intake/photo", json={"name": "b.pdf", "period": P, "base64": base64.b64encode(b"%PDF-" + bytes([n])).decode()}, headers=h)
    monkeypatch.setattr(llm, "complete", reply({**good, "invoice_no": "INV-8"}))
    r = send(1).json()
    assert r["state"] == "review" and "low_trust:invoice_no" in r["flags"]
    monkeypatch.setattr(llm, "complete", reply(good))
    assert send(2).json()["state"] == "clean"
    assert view(client, h)["bills"] == 1


def test_a_pdf_with_no_text_or_a_broken_one_says_what_to_do_instead():
    from fastapi import HTTPException
    from pypdf import PdfWriter
    from app.intake.photo_api import _pdf_text
    w, buf = PdfWriter(), io.BytesIO()
    w.add_blank_page(100, 100)
    w.write(buf)
    for data, words in ((buf.getvalue(), "photo"), (b"%PDF-broken", "could not be opened")):
        with pytest.raises(HTTPException) as e:
            _pdf_text(data)
        assert words in e.value.detail


def test_one_tax_type_never_supports_another_in_credit_at_risk(client):
    h, _ = new_owner(client)
    books(client, h, bill(1, "A1", 100), bill(2, "B1", 40))  # both booked as IGST
    split = {**inv("A1", 100), "igst": 0, "cgst": 50, "sgst": 50}  # same total, other tax types
    load_2b(client, h, statement({1: [split], 2: [inv("B1", 40)]}))
    mid = next(m["id"] for m in client.get("/api/months", headers=h).json() if m["period"] == P)
    g = client.get(f"/api/months/{mid}/guard", headers=h).json()
    assert (g["claimed"], g["supported"], g["excess"]) == ("140.00", "40.00", "100.00")
    assert [r["invoice_no"] for r in g["invoices"]] == ["A1"]
    assert view(client, h)["buckets"]["differs"]["amount"] == "100.00"  # the two screens agree
    with connect() as conn:  # a notice about total credit still nets the types
        tenant = conn.execute("select tenant_id from month where id = %s", (mid,)).fetchone()["tenant_id"]
        assert guard.from_db(conn, tenant, P, "total")["excess"] == "0.00"


def test_credit_at_risk_shows_the_same_figures_as_the_home_page(client):
    h, _ = new_owner(client)
    books(client, h, bill(1, "A1", 1000), bill(2, "B1", 500), bill(3, "C1", 300, "Staff Welfare", "lunch catering"), bill(4, "D1", 200), bill(5, "E1", 90))
    mid = next(m["id"] for m in client.get("/api/months", headers=h).json() if m["period"] == P)
    risk = lambda: client.get(f"/api/months/{mid}/leakage", headers=h).json()
    assert risk()["safe"] is None  # nothing to compare with yet, so no figure
    load_2b(client, h, statement({1: [inv("A1", 1000)], 2: [inv("B1", 400)], 3: [inv("C1", 300)], 5: [inv("E1", 90)]}))
    answer(client, h, s1="business", s2="business", s3="FOOD_BEVERAGE")
    v, r = view(client, h), risk()
    assert r["safe"] == v["safe"] == "1400.00"
    assert {k: b["amount"] for k, b in r["outside"].items()} == {k: b["amount"] for k, b in v["buckets"].items()}
    # 100 differs, 200 not reported, 90 waits for an answer. The blocked 300 can never be claimed, so it is not at risk.
    assert r["total"] == "390.00" == f"{sum(Decimal(b['amount']) for b in r['buckets']):.2f}"
    assert r["outside"]["blocked"] == {"amount": "300.00", "count": 1, "stuck": False}


def test_credit_at_risk_ages_every_bill_not_only_the_200_the_home_page_lists(client):
    h, _ = new_owner(client)
    books(client, h, *(bill(1, f"N{i}", 10) for i in range(205)))
    load_2b(client, h, statement({2: [inv("Z1", 5)]}))
    mid = view(client, h)["id"]
    r = client.get(f"/api/months/{mid}/leakage", headers=h).json()
    assert r["total"] == "2050.00" and sum(b["count"] for b in r["buckets"]) == 205
