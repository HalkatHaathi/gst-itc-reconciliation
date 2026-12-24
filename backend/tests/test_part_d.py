from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.eligibility import mixed
from app.main import app
from app.match.run import run_matching
from app.rules import table


# ---- hand-computed arithmetic ----

def test_input_reversal_is_credit_times_the_exempt_share():
    assert mixed.input_reversal(D(10000), D(200000), D(1000000)) == D("2000.00")
    assert mixed.input_reversal(D(100), D(1), D(3)) == D("33.33")
    assert mixed.input_reversal(D(100), D(0), D(500)) == D("0.00")


def test_a_ratio_that_cannot_be_right_gives_no_answer():
    assert mixed.input_reversal(D(100), D(5), D(0)) is None
    assert mixed.input_reversal(D(100), D(6), D(5)) is None
    assert mixed.input_reversal(D(100), D(-1), D(5)) is None


def test_capital_goods_credit_is_spread_over_the_months_from_the_rule_table():
    assert mixed.capital_month_reversal(D(60000), 60, D(200000), D(1000000)) == D("200.00")
    assert mixed.capital_month_reversal(D(60000), 30, D(200000), D(1000000)) == D("400.00")
    assert mixed.capital_month_reversal(D(60000), 0, D(1), D(2)) is None


def test_months_between_and_value_shapes():
    assert mixed.months_between("2026-11", "2027-02") == 3 and mixed.months_between("2026-11", "2026-11") == 0
    assert mixed.months_ok({"months": 12}) == 12 and mixed.months_ok({"months": 0}) is None and mixed.months_ok(None) is None
    assert mixed.split_ok({"same_state": "cgst_sgst", "different_state": "igst"}) and not mixed.split_ok({"same_state": "igst"})


def test_the_state_split_check():
    f = mixed.split_problem
    assert f("27", "27", D(0), D(9), D(9)) is None and f("27", "29", D(18), D(0), D(0)) is None
    assert "IGST" in f("27", "27", D(18), D(0), D(0)) and "another state" in f("27", "29", D(0), D(9), D(9))
    assert f(None, "29", D(0), D(9), D(9)) is None
    assert mixed.state_of("27AAAAA0000A1Z5") == "27" and mixed.state_of("") is None and mixed.state_of("UNREGISTERED") is None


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
        conn.execute("delete from worksheet_signoff")
        conn.execute("delete from mixed_use_input")
        conn.execute("delete from common_ledger")
        conn.execute("delete from book_record where invoice_no like 'PDTEST-%'")
        conn.execute("update tenant set registration = 'regular'")
        conn.execute("delete from rule")
        table.seed(conn)
        run_matching(conn, 1)


def hdr(client, email):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def month(client, h):
    return next(m["id"] for m in client.get("/api/months", headers=h).json() if m["period"] == "2026-11")


def verify(client, key, value):
    ca = hdr(client, "ca@a.test")
    rid = next(r["id"] for r in client.get("/api/rules", headers=ca).json() if r["key"] == key)
    assert client.post(f"/api/rules/{rid}/resolve", json={"outcome": "revised", "source_checked": "test", "new_value": value}, headers=ca).status_code == 200


def own_state():
    with connect() as conn:
        return conn.execute("select gstin from tenant where id = 1").fetchone()["gstin"][:2]


def add(no, ledger, igst=0, cgst=900, sgst=900, gstin="29BBBBB1111B1Z5", recipient=None):
    with connect() as conn:
        n = conn.execute("select coalesce(max(row_no), 0) + 1 as n from book_record where tenant_id = 1 and period = '2026-11'").fetchone()["n"]
        return conn.execute(
            "insert into book_record (tenant_id, period, row_no, supplier_name, supplier_gstin, invoice_no, invoice_date, taxable, igst, cgst, sgst, total, ledger, recipient_gstin)"
            " values (1, '2026-11', %s, 'Part D Supplier', %s, %s, '2026-11-05', 10000, %s, %s, %s, 11800, %s, %s) returning id", (n, gstin, no, igst, cgst, sgst, ledger, recipient)).fetchone()["id"]


def sheet(client, who="approver@a.test"):
    h = hdr(client, who)
    r = client.get(f"/api/months/{month(client, h)}/eligibility-d", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_mixed_use_ratios_come_from_tenant_inputs_and_are_a_working_paper(client):
    ap = hdr(client, "approver@a.test")
    add("PDTEST-1", "Common inputs", cgst=500, sgst=500)
    add("PDTEST-2", "Common inputs", cgst=500, sgst=500)
    s = sheet(client)
    assert "Working paper" in s["note"] and s["mixed_use"] == [] and any("turnover" in n for n in s["notes"])
    client.put("/api/mixed-use/ledgers", json={"ledgers": {"Common inputs": "input"}}, headers=ap)
    client.put("/api/mixed-use/inputs", json={"period": "2026-11", "exempt_turnover": "200000", "total_turnover": "1000000"}, headers=hdr(client, "executive@a.test"))
    s = sheet(client)
    own = [l for l in s["mixed_use"] if l["what"].startswith("Common inputs")]
    assert own[0]["amount"] == "400.00"  # 2000 of credit x one fifth
    assert any(l["what"].startswith("Common inputs") and l["state"] == "Working paper" for l in s["mixed_use"])


def test_capital_goods_follow_the_rule_table_spread(client):
    ap = hdr(client, "approver@a.test")
    add("PDTEST-1", "Machinery", cgst=3000, sgst=3000)
    client.put("/api/mixed-use/ledgers", json={"ledgers": {"Machinery": "capital"}}, headers=ap)
    client.put("/api/mixed-use/inputs", json={"period": "2026-11", "exempt_turnover": "200000", "total_turnover": "1000000"}, headers=ap)
    s = sheet(client)
    assert not any("Capital" in l["what"] for l in s["mixed_use"]) and any("capital goods spread" in n for n in s["notes"])
    verify(client, "capital_goods_months", {"months": 12})
    cap = [l for l in sheet(client)["mixed_use"] if l["what"].startswith("Capital goods PDTEST-1")]
    assert cap[0]["amount"] == "100.00" and cap[0]["state"] == "Verified"  # 6000 / 12 x one fifth


def test_input_inputs_are_validated(client):
    ap = hdr(client, "approver@a.test")
    for bad in ({"exempt_turnover": "600", "total_turnover": "500"}, {"exempt_turnover": "-1", "total_turnover": "500"}, {"exempt_turnover": "1", "total_turnover": "0"}):
        assert client.put("/api/mixed-use/inputs", json={"period": "2026-11", **bad}, headers=ap).status_code == 422
    assert client.put("/api/mixed-use/ledgers", json={"ledgers": {"X": "other"}}, headers=ap).status_code == 422
    assert client.put("/api/mixed-use/ledgers", json={"ledgers": {"X": "input"}}, headers=hdr(client, "executive@a.test")).status_code == 403


def test_the_state_split_is_checked_only_with_a_verified_rule(client):
    me = own_state()
    other = "29" if me != "29" else "27"
    add("PDTEST-1", "Freight", igst=1800, cgst=0, sgst=0, gstin=f"{me}BBBBB1111B1Z5")  # within the state but charged IGST
    add("PDTEST-2", "Freight", igst=0, cgst=900, sgst=900, gstin=f"{other}BBBBB1111B1Z5")  # across states but charged CGST and SGST
    add("PDTEST-3", "Freight", igst=1800, cgst=0, sgst=0, gstin=f"{other}BBBBB1111B1Z5")  # fine
    s = sheet(client)
    assert s["state_split"] == [] and "tax_split_by_state" in s["queue"]
    verify(client, "tax_split_by_state", {"same_state": "cgst_sgst", "different_state": "igst"})
    got = {l["invoice_no"]: l["problem"] for l in sheet(client)["state_split"] if l["invoice_no"].startswith("PDTEST-")}
    assert sorted(got) == ["PDTEST-1", "PDTEST-2"] and "IGST" in got["PDTEST-1"]


def test_invoices_with_no_buyer_gstin_are_flagged_with_a_prompt(client):
    add("PDTEST-1", "Online purchase", recipient="")
    add("PDTEST-2", "Online purchase")
    flagged = [x for x in sheet(client)["no_buyer_gstin"] if x["invoice_no"].startswith("PDTEST-")]
    assert [x["invoice_no"] for x in flagged] == ["PDTEST-1"] and "ask for a new invoice" in flagged[0]["action"]


def test_branch_invoices_are_listed_for_distribution(client):
    add("PDTEST-1", "Rent", recipient="29BRNCH0000B1Z5")
    add("PDTEST-2", "Rent", recipient="29BRNCH0000B1Z5")
    br = [b for b in sheet(client)["branches"] if b["recipient_gstin"] == "29BRNCH0000B1Z5"]
    assert br[0]["invoices"] == 2 and br[0]["tax"] == "3600.00" and "Needs CA" in br[0]["isd_note"]


def test_composition_and_unregistered_buyers_are_refused_with_a_reason(client):
    ap = hdr(client, "approver@a.test")
    mid = month(client, ap)
    assert client.put("/api/scope", json={"registration": "composition"}, headers=hdr(client, "executive@a.test")).status_code == 403
    for reg, word in (("composition", "composition"), ("unregistered", "unregistered")):
        assert client.put("/api/scope", json={"registration": reg}, headers=ap).status_code == 200
        r = client.get(f"/api/months/{mid}/eligibility-d", headers=ap)
        assert r.status_code == 409 and word in r.json()["detail"]
        m = client.post(f"/api/months/{mid}/match", headers=ap)
        assert m.status_code == 409 and word in m.json()["detail"]
    assert client.put("/api/scope", json={"registration": "other"}, headers=ap).status_code == 422
    client.put("/api/scope", json={"registration": "regular"}, headers=ap)
    assert client.get(f"/api/months/{mid}/eligibility-d", headers=ap).status_code == 200


def test_the_approver_signs_and_a_later_change_shows_and_needs_ca_rules_reach_the_ca_queue(client):
    ap = hdr(client, "approver@a.test")
    mid = month(client, ap)
    assert client.post(f"/api/months/{mid}/eligibility-d/sign", headers=hdr(client, "executive@a.test")).status_code == 403
    snap = client.post(f"/api/months/{mid}/eligibility-d/sign", headers=ap).json()
    assert "tax_split_by_state" in snap["queue"]
    s = sheet(client)
    assert s["signoff"]["by"] == "approver@a.test" and s["signoff"]["changed_since"] is False and "tax_split_by_state" in s["signoff"]["had_needs_ca"]
    add("PDTEST-1", "Online purchase", recipient="")
    assert sheet(client)["signoff"]["changed_since"] is True
    q = {i["key"] for i in client.get("/api/verification-queue", headers=hdr(client, "ca@a.test")).json()}
    assert set(s["queue"]) <= q
    ev = [e for e in client.get("/api/audit", params={"object_type": "month"}, headers=ap).json() if e["action"] == "eligibility_d.sign"]
    assert ev and ev[0]["role"] == "approver"


def test_another_tenant_cannot_read_the_worksheet(client):
    ap = hdr(client, "approver@a.test")
    assert client.get(f"/api/months/{month(client, ap)}/eligibility-d", headers=hdr(client, "approver@b.test")).status_code == 404
