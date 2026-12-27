import base64
import io
import json
import zipfile
from datetime import date
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.gstin import make_gstin
from app.intake import evalset, mapping, normalise, read
from app.main import app
from app.match.run import run_matching

G = make_gstin("27", "AAAAA0000A")
HEAD = "Supplier GSTIN,Invoice No,Invoice Date,Taxable Value,CGST,SGST,IGST,Invoice Value,Party Name"


def csv_text(*rows, head=HEAD):
    return "\n".join([head, *rows]) + "\n"


GOOD = f"{G},ITEST-1,05-11-2026,1000.00,90.00,90.00,0,1180.00,Shree Traders"


def xlsx(grid) -> str:
    shared, rows = [], []
    for r, row in enumerate(grid, 1):
        cells = ""
        for c, v in enumerate(row):
            if v == "":
                continue
            shared.append(str(v))
            cells += f'<c r="{chr(65 + c)}{r}" t="s"><v>{len(shared) - 1}</v></c>'
        rows.append(f'<row r="{r}">{cells}</row>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>' + "".join(rows) + "</sheetData></worksheet>")
        z.writestr("xl/sharedStrings.xml", '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">' + "".join(f"<si><t>{s}</t></si>" for s in shared) + "</sst>")
    return base64.b64encode(buf.getvalue()).decode()


# ---- reading ----

def test_csv_json_and_xlsx_read_to_the_same_rows():
    k, h, rows = read.read("a.csv", csv_text(GOOD), None)
    assert (k, h[0], rows[0]["Invoice No"]) == ("csv", "Supplier GSTIN", "ITEST-1")
    j = json.dumps({"data": [{"Supplier GSTIN": G, "Invoice No": "ITEST-1", "Taxable Value": 1000}]})
    k, h, rows = read.read("a.json", j, None)
    assert k == "json" and rows[0]["Taxable Value"] == "1000"
    k, h, rows = read.read("a.xlsx", None, xlsx([["Supplier GSTIN", "Invoice No", "Taxable Value"], [G, "ITEST-1", "1000"]]))
    assert k == "xlsx" and rows[0]["Invoice No"] == "ITEST-1"


def test_a_title_above_the_header_row_is_skipped_as_in_a_tally_export():
    k, h, rows = read.read("t.csv", "Purchase Register\n" + csv_text(GOOD), None)
    assert h[0] == "Supplier GSTIN" and len(rows) == 1


@pytest.mark.parametrize("name,text,b64", [("a.pdf", "x", None), ("a.csv", "only,a,header\n", None), ("a.xlsx", None, base64.b64encode(b"not a zip").decode()),
                                           ("a.json", "{not json", None), ("a.csv", "a,b,c,a\n1,2,3,4\n", None)])
def test_unreadable_files_are_refused_with_a_reason(name, text, b64):
    with pytest.raises(read.Unreadable):
        read.read(name, text, b64)


# ---- mapping ----

def test_known_headers_map_and_unseen_ones_become_proposals():
    assert mapping.propose("GSTIN/UIN", []) == ("supplier_gstin", "known")
    assert mapping.propose("Seller GST No", []) == ("supplier_gstin", "words")
    assert mapping.propose("Mystery", [G, G, G]) == ("supplier_gstin", "values")
    assert mapping.propose("Mystery", ["05-11-2026", "06-11-2026"]) == ("invoice_date", "values")
    assert mapping.propose("Mystery", ["x", "y"]) == (None, "none")


def test_the_mapping_accuracy_on_unseen_layouts_is_reported_and_words_beat_synonyms():
    r = evalset.run()
    assert r["methods"]["words plus value shape"]["accuracy"] > r["methods"]["known synonyms only"]["accuracy"]
    assert r["fields"] == 55


# ---- normalising ----

M = {"supplier_gstin": "g", "invoice_no": "n", "invoice_date": "d", "taxable": "t", "igst": "i", "cgst": "c", "sgst": "s", "total": "v"}


def norm(**kw):
    row = dict(g=G, n="X1", d="05-11-2026", t="1000", i="0", c="90", s="90", v="1180")
    row.update(kw)
    return normalise.normalise(row, M, "2026-11")


def test_a_clean_row_has_no_flags_and_typed_values():
    rec, flags = norm()
    assert flags == [] and rec["invoice_date"] == "2026-11-05" and rec["total"] == "1180"


def test_each_check_raises_its_flag():
    assert "gstin_invalid" in norm(g=G[:-1] + ("A" if G[-1] != "A" else "B"))[1]
    assert "gstin_missing" in norm(g="")[1] and "invoice_no_missing" in norm(n="")[1]
    assert "date_unreadable" in norm(d="32-13-2026")[1] and "date_outside_window" in norm(d="05-12-2026")[1] and "date_outside_window" in norm(d="05-01-2020")[1]
    assert "total_mismatch" in norm(v="1500")[1] and "total_mismatch" not in norm(v="1180.50")[1]  # a rupee of rounding is allowed
    assert "taxable_unreadable" in norm(t="abc")[1] and "igst_negative" in norm(i="-5")[1]


def test_dates_and_amounts_are_read_in_the_ways_offices_write_them():
    assert normalise.parse_date("05-Nov-26") == date(2026, 11, 5) and normalise.parse_date("2026-11-05") == date(2026, 11, 5) and normalise.parse_date("46331") == date(2026, 11, 5)
    assert normalise.parse_money("1,18,000.50") == D("118000.50") and normalise.parse_money("(500)") == D("-500") and normalise.parse_money("₹ 90") == D("90") and normalise.parse_money("") == D(0)
    assert normalise.parse_money("12x") is None


def test_a_missing_total_column_is_worked_out_from_the_parts():
    m = {k: v for k, v in M.items() if k != "total"}
    rec, flags = normalise.normalise(dict(g=G, n="X", d="05-11-2026", t="1000", i="0", c="90", s="90"), m, "2026-11")
    assert rec["total"] == "1180" and flags == []


# ---- API ----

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
        conn.execute("delete from book_record where invoice_no like 'ITEST-%'")
        conn.execute("delete from intake_file")
        conn.execute("delete from column_map")
        conn.execute("delete from month where period = '2026-10'")
        conn.execute("update month set invoice_count = (select count(*) from book_record b where b.tenant_id = month.tenant_id and b.period = month.period) where tenant_id = 1")
        run_matching(conn, 1)


def hdr(client, email="executive@a.test"):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def post(client, path, text, period="2026-11", name="a.csv", who="executive@a.test", **kw):
    return client.post(path, json={"name": name, "period": period, "text": text, **kw}, headers=hdr(client, who))


def count():
    with connect() as conn:
        return conn.execute("select count(*) as n from book_record where invoice_no like 'ITEST-%'").fetchone()["n"]


def test_preview_stores_nothing_and_shows_the_mapping(client):
    r = post(client, "/api/intake/preview", csv_text(GOOD)).json()
    assert r["missing"] == [] and {c["field"] for c in r["columns"]} >= {"supplier_gstin", "invoice_no"} and count() == 0


def test_clean_rows_reach_the_books_and_flagged_rows_wait_for_a_person(client):
    bad = f"{G},ITEST-2,05-11-2026,1000.00,90.00,90.00,0,1500.00,Shree Traders"  # total does not add up
    r = post(client, "/api/intake/commit", csv_text(GOOD, bad)).json()
    assert (r["clean"], r["review"]) == (1, 1) and count() == 1
    q = client.get("/api/intake/review", headers=hdr(client)).json()
    assert q[0]["flags"] == ["total_mismatch"] and q[0]["raw"]["Invoice No"] == "ITEST-2"
    with connect() as conn:
        assert conn.execute("select invoice_count from month where period = '2026-11' and tenant_id = 1").fetchone()["invoice_count"] >= 1


def test_accepting_with_a_fix_rechecks_and_inserts_and_rejecting_does_not(client):
    bad = f"{G},ITEST-2,05-11-2026,1000.00,90.00,90.00,0,1500.00,S"
    worse = f"{G},ITEST-3,05-11-2026,1000.00,90.00,90.00,0,1500.00,S"
    post(client, "/api/intake/commit", csv_text(bad, worse))
    a, b = (x["id"] for x in client.get("/api/intake/review", headers=hdr(client)).json())
    r = client.post(f"/api/intake/rows/{a}/decision", json={"decision": "accept", "fix": {"total": "1180"}}, headers=hdr(client))
    assert r.status_code == 200 and count() == 1
    assert client.post(f"/api/intake/rows/{a}/decision", json={"decision": "accept"}, headers=hdr(client)).status_code == 409
    assert client.post(f"/api/intake/rows/{b}/decision", json={"decision": "reject"}, headers=hdr(client)).status_code == 200 and count() == 1
    assert client.post(f"/api/intake/rows/{b}/decision", json={"decision": "accept", "fix": {"bogus": "1"}}, headers=hdr(client, "approver@a.test")).status_code in (409, 422)
    ev = [e for e in client.get("/api/audit", params={"object_type": "intake_row"}, headers=hdr(client, "approver@a.test")).json()]
    assert {e["action"] for e in ev} >= {"intake.accept", "intake.reject"}


def test_an_unseen_header_needs_a_person_before_anything_loads_and_the_mapping_is_remembered(client):
    head = "Seller GST No,Our Ref No,Bill Dt,Net Amount,C-GST,S-GST,IGST,Bill Total"
    row = f"{G},ITEST-4,05-11-2026,1000,90,90,0,1180"
    r = post(client, "/api/intake/commit", csv_text(row, head=head))
    assert r.status_code == 409 and "Seller GST No" in r.json()["detail"] and count() == 0
    pv = post(client, "/api/intake/preview", csv_text(row, head=head)).json()
    assert pv["missing"] == [] and {c["how"] for c in pv["columns"]} & {"words"}
    conf = {c["header"]: c["field"] for c in pv["columns"] if c["field"]}
    assert client.put("/api/intake/mapping", json={"columns": conf}, headers=hdr(client)).status_code == 200
    assert post(client, "/api/intake/commit", csv_text(row, head=head)).json()["clean"] == 1
    again = post(client, "/api/intake/commit", csv_text(row, head=head))
    assert again.status_code == 409 and "already loaded" in again.json()["detail"]


def test_a_missing_required_column_is_refused_and_a_mapping_cannot_double_up(client):
    r = post(client, "/api/intake/commit", csv_text("1,2,3", head="Invoice No,Invoice Date,Taxable Value"))
    assert r.status_code == 422 and "supplier_gstin" in r.json()["detail"]
    assert client.put("/api/intake/mapping", json={"columns": {"a": "invoice_no", "b": "invoice_no"}}, headers=hdr(client)).status_code == 422
    assert client.put("/api/intake/mapping", json={"columns": {"a": "nope"}}, headers=hdr(client)).status_code == 422


def test_xlsx_loads_a_new_month_and_another_company_sees_nothing(client):
    grid = [["Supplier GSTIN", "Invoice No", "Invoice Date", "Taxable Value", "CGST", "SGST", "IGST", "Invoice Value"], [G, "ITEST-5", "05-10-2026", "1000", "90", "90", "0", "1180"]]
    r = client.post("/api/intake/commit", json={"name": "a.xlsx", "period": "2026-10", "base64": xlsx(grid)}, headers=hdr(client))
    assert r.status_code == 200 and r.json()["clean"] == 1
    assert client.get("/api/intake/review", headers=hdr(client, "executive@b.test")).json() == []
    assert client.get("/api/intake/mapping", headers=hdr(client, "executive@b.test")).json() == []


def test_period_and_login_are_required(client):
    assert client.post("/api/intake/preview", json={"name": "a.csv", "period": "2026-13", "text": "x"}, headers=hdr(client)).status_code == 422
    assert client.post("/api/intake/preview", json={"name": "a.csv", "period": "2026-11", "text": "x"}).status_code == 401


def test_a_row_cannot_be_accepted_until_its_values_pass_the_checks():
    from app.intake.api import _recheck
    good = dict(supplier_name="A", supplier_gstin="UNREGISTERED", invoice_no="1", invoice_date="2026-11-05", taxable="1000", igst="0", cgst="90", sgst="90", total="1180", ledger="", narration=None)
    assert _recheck(good, "2026-11")[1] == []
    assert "gstin_invalid" in _recheck(good | {"supplier_gstin": "27BAD"}, "2026-11")[1]
    assert "gstin_missing" in _recheck(good | {"supplier_gstin": ""}, "2026-11")[1]
    assert "total_mismatch" in _recheck(good | {"total": "1500"}, "2026-11")[1]
    assert "cgst_unreadable" in _recheck(good | {"cgst": None}, "2026-11")[1]
    assert "date_unreadable" in _recheck(good | {"invoice_date": None}, "2026-11")[1]


def test_a_signed_off_month_takes_no_new_bills_until_it_is_reopened(client):
    bad = f"{G},ITEST-2,05-10-2026,1000.00,90.00,90.00,0,1500.00,S"
    post(client, "/api/intake/commit", csv_text(bad), period="2026-10")
    row = client.get("/api/intake/review", headers=hdr(client)).json()[0]["id"]
    with connect() as conn:
        conn.execute("update month set status = 'approved' where tenant_id = 1 and period = '2026-10'")
    good = f"{G},ITEST-1,05-10-2026,1000.00,90.00,90.00,0,1180.00,Shree Traders"
    r = post(client, "/api/intake/commit", csv_text(good), period="2026-10")
    assert r.status_code == 409 and "signed off" in r.json()["detail"] and count() == 0
    assert client.post(f"/api/intake/rows/{row}/decision", json={"decision": "accept", "fix": {"total": "1180"}}, headers=hdr(client)).status_code == 409 and count() == 0
    with connect() as conn:
        conn.execute("update month set status = 'open' where tenant_id = 1 and period = '2026-10'")
    assert post(client, "/api/intake/commit", csv_text(good), period="2026-10").status_code == 200 and count() == 1


def test_a_small_xlsx_that_unpacks_huge_is_refused_before_it_is_read():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", b" " * (read.MAX_UNZIPPED + 1))
    assert len(buf.getvalue()) < 200_000  # what was uploaded is tiny
    with pytest.raises(read.Unreadable, match="too big"):
        read.read("bomb.xlsx", None, base64.b64encode(buf.getvalue()).decode())


def test_two_matching_runs_in_one_company_wait_for_each_other_instead_of_failing(client):
    import threading
    first, errors = connect(), []
    run_matching(first, 1)  # holds the company's matching lock until it commits

    def second():
        try:
            with connect() as conn:
                run_matching(conn, 1)
        except Exception as e:  # without the lock: duplicate key on match_status
            errors.append(e)

    t = threading.Thread(target=second)
    t.start()
    t.join(1)
    assert t.is_alive()  # it is waiting, not failing
    first.commit()
    first.close()
    t.join(30)
    assert not t.is_alive() and errors == []


def test_matching_again_rewrites_only_the_results_that_changed(client):
    def stamps():
        with connect() as conn:
            run_matching(conn, 1)
            return {(r["side"], r["record_id"]): (r["xmin"], r["status"]) for r in conn.execute("select side, record_id, xmin::text, status from match_status where tenant_id = 1").fetchall()}
    before = stamps()
    assert before and stamps() == before  # nothing changed, nothing written
    post(client, "/api/intake/commit", csv_text(GOOD))
    after = stamps()
    new = [k for k in after if k not in before]
    assert len(new) == 1 and after[new[0]][1] == "only_in_books"
    assert sum(after[k][0] != v[0] for k, v in before.items()) <= 2  # at most the rows the new bill could touch


# ---- which comes first, the day or the month ----

NOV = "2026-11"


@pytest.mark.parametrize("column,order", [(["05/11/2026", "25/11/2026"], "day"), (["11/05/2026", "11/25/2026"], "month"), (["05/11/2026", "06/11/2026"], None),
                                          (["25/11/2026", "11/26/2026"], "mixed"), (["46331", "25/11/2026"], "mixed"), (["46331", "46332"], None), (["2026-11-05", ""], None)])
def test_the_whole_column_says_which_way_its_dates_are_written(column, order):
    assert normalise.date_order(column) == order


@pytest.mark.parametrize("text,order,got,other", [
    ("05/11/2026", None, date(2026, 11, 5), None),  # nothing says, and day first fits the month
    ("11/05/2026", None, date(2026, 5, 11), date(2026, 11, 5)),  # nothing says, and month first fits better: ask
    ("11/05/2026", "day", date(2026, 5, 11), None),  # a late bill in a file known to be day first
    ("11/05/2026", "month", date(2026, 11, 5), None),
    ("11/25/2026", "month", date(2026, 11, 25), None),
    ("05/11/2026", "month", date(2026, 5, 11), date(2026, 11, 5)),  # one typing error must not turn a whole Indian file round unseen
    ("11/05/2026", "mixed", date(2026, 5, 11), date(2026, 11, 5)),
    ("05/11/2026", "mixed", date(2026, 11, 5), None),
    ("46153", "mixed", date(2026, 5, 11), date(2026, 11, 5)),  # Excel already swapped it
    ("46153", None, date(2026, 5, 11), None),
    ("11/11/2026", "mixed", date(2026, 11, 11), None),
    ("2026-05-11", "month", date(2026, 5, 11), None),
    ("11/25/2026", None, None, None)])
def test_a_date_is_read_the_way_its_column_is_written_or_a_person_is_asked(text, order, got, other):
    assert normalise.read_date(text, order, NOV) == (got, other)


def dated(no, day):
    return f"{G},ITEST-{no},{day},1000.00,90.00,90.00,0,1180.00,Shree Traders"


def test_a_month_first_file_loads_with_the_right_dates(client):
    r = post(client, "/api/intake/commit", csv_text(dated(1, "11/05/2026"), dated(2, "11/25/2026"))).json()
    assert (r["clean"], r["review"], r["month_first"]) == (2, 0, True)
    with connect() as conn:
        got = conn.execute("select invoice_date from book_record where invoice_no like 'ITEST-%' order by invoice_no").fetchall()
    assert [g["invoice_date"] for g in got] == [date(2026, 11, 5), date(2026, 11, 25)]


def test_a_date_that_could_be_either_waits_for_a_person_who_settles_it(client):
    r = post(client, "/api/intake/commit", csv_text(dated(1, "11/05/2026"), dated(2, "11/06/2026"))).json()
    assert (r["clean"], r["review"], r["month_first"]) == (0, 2, False)
    a, b = client.get("/api/intake/review", headers=hdr(client)).json()
    assert a["flags"] == ["date_order:2026-11-05"] and a["record"]["invoice_date"] == "2026-05-11"
    say = lambda i, **fix: client.post(f"/api/intake/rows/{i}/decision", json={"decision": "accept", "fix": fix}, headers=hdr(client)).status_code
    assert say(a["id"], invoice_date="2026-11-05") == 200 and say(b["id"]) == 200  # corrected, and accepted as it stood
    with connect() as conn:
        got = conn.execute("select invoice_date from book_record where invoice_no like 'ITEST-%' order by invoice_no").fetchall()
    assert [g["invoice_date"] for g in got] == [date(2026, 11, 5), date(2026, 6, 11)]
