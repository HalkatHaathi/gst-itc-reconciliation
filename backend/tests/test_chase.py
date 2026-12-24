from datetime import date
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.gstin import make_gstin
from app.main import app
from app.match.run import run_matching
from app.rules import table
from app.suppliers import evalset, feed, risk

G1, G2, G3 = (make_gstin("29", p) for p in ("BBBBB1111B", "CCCCC2222C", "DDDDD3333D"))


# ---- the simulated feed ----

def test_a_filing_shows_only_after_the_lag_and_some_suppliers_are_invisible():
    as_of = date(2026, 12, 9)
    assert feed.observe(date(2026, 12, 7), as_of, "s", "G", "2026-11")["state"] in ("filed", "unknown")
    seen = [feed.observe(date(2026, 12, 8), as_of, "s", f"G{i}", "2026-11")["state"] for i in range(400)]
    assert "filed" not in seen  # filed on the 8th, lag of two days: not yet visible on the 9th
    assert set(seen) == {"not_filed", "unknown"} and 0.08 < seen.count("unknown") / 400 < 0.22
    assert {feed.observe(date(2026, 12, 1), as_of, "s", f"G{i}", "2026-11")["state"] for i in range(400)} == {"filed", "unknown"}
    assert feed.observe(None, as_of, "s", "G9", "2026-11")["state"] in ("not_filed", "unknown")
    assert feed.observe(None, as_of, "s", "G9", "2026-11") == feed.observe(None, as_of, "s", "G9", "2026-11")  # the same question gets the same answer


# ---- scores ----

def test_features_and_the_two_simple_scores():
    s = risk.Supplier("G", late_history=[True, False, True, False], frequency="quarterly", feed="not_filed")
    f = risk.features(s)
    assert f[0] == 0.5 and f[1] == 0.5 and f[3] == 1.0 and f[5] == 1.0  # half late, last late 2 months ago -> 1/(1+1)
    assert risk.recency_score(f) == 0.5
    assert risk.rules_score(f) == pytest.approx(0.4 * 0.5 + 0.1 + 0.25)
    assert risk.rules_score(risk.features(risk.Supplier("G", status="cancelled", late_history=[True, True], feed="not_filed"))) == 1.0
    assert risk.recency_score(risk.features(risk.Supplier("G"))) == 0.0


def test_reasons_never_state_a_default_as_fact():
    s = risk.Supplier("G", late_history=[True, False], feed="not_filed")
    text = " ".join(risk.reasons(s)).lower()
    assert "simulated" in text and "defaulted" not in text and "evaded" not in text


def test_ask_types():
    f = lambda **k: risk.ask_type(risk.Supplier("G", **k), False, True)
    assert f() == "file_gstr1" and f(frequency="quarterly") == "use_iff" and f(status="cancelled") == "ask_ca"
    assert risk.ask_type(risk.Supplier("G"), True, True) == "issue_irn" and risk.ask_type(risk.Supplier("G"), False, False) == "fix_gstin"


# ---- evaluation ----

def test_risk_ranking_is_compared_with_a_rules_only_score_and_a_recency_heuristic():
    r = evalset.run()
    assert set(r["scorers"]) == {"rules only", "recency heuristic", "local model (stand-in for System 1)"}
    assert r["synthetic"] and "simulated" in r["feed"] and "Score head was not run" in r["note"]
    for v in r["scorers"].values():
        assert set(v) >= {"auc", "spearman", "precision_at_20_by_risk", "missing_invoices_recalled_by_loss", "missing_invoices_recalled_by_risk"}
        assert 0 <= v["missing_invoices_recalled_by_risk"] <= 1
    assert r["missing_invoices"] > 30 and 0 < r["positive_rate"] < 1
    # the point of ranking: risk order must beat the month's base rate for the rules score, and the recency heuristic is reported even though it does not
    assert r["scorers"]["rules only"]["precision_at_20_by_risk"] > r["positive_rate"]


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
        conn.execute("delete from chase_item")
        conn.execute("delete from supplier_filing")
        conn.execute("delete from supplier")
        conn.execute("delete from eway_bill")
        conn.execute("delete from chase_setting")
        conn.execute("delete from rcm_result")
        conn.execute("delete from book_record where invoice_no like 'PCTEST-%'")
        conn.execute("delete from rule")
        table.seed(conn)
        run_matching(conn, 1)


def hdr(client, email="executive@a.test"):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def mid(client):
    h = hdr(client)
    return next(m["id"] for m in client.get("/api/months", headers=h).json() if m["period"] == "2026-11")


def add(no, gstin, total=11800, irn=None, igst=1800):
    with connect() as conn:
        n = conn.execute("select coalesce(max(row_no), 0) + 1 as n from book_record where tenant_id = 1 and period = '2026-11'").fetchone()["n"]
        i = conn.execute("insert into book_record (tenant_id, period, row_no, supplier_name, supplier_gstin, invoice_no, invoice_date, taxable, igst, cgst, sgst, total, ledger, irn)"
                         " values (1, '2026-11', %s, 'Chase Test Supplier', %s, %s, '2026-11-05', 10000, %s, 0, 0, %s, 'Goods', %s) returning id", (n, gstin, no, igst, total, irn)).fetchone()["id"]
        run_matching(conn, 1)
    return i


def build(client):
    h = hdr(client)
    assert client.post(f"/api/months/{mid(client)}/chase/build", headers=h).status_code == 200
    r = client.get(f"/api/months/{mid(client)}/chase", headers=h).json()
    r["mine"] = [i for i in r["items"] if i["invoices"] and i["invoices"][0]["invoice_no"].startswith("PCTEST-")]
    return r


def test_every_screen_and_export_says_the_feed_is_simulated(client):
    add("PCTEST-1", G1)
    h = hdr(client)
    client.post(f"/api/months/{mid(client)}/supplier-feed/simulate", headers=hdr(client, "approver@a.test"))
    r = build(client)
    assert "SIMULATED" in r["banner"] and r["state"] == "Unverified lead" and all(i["simulated"] for i in r["items"])
    c = client.get(f"/api/months/{mid(client)}/chase.csv", headers=h)
    assert c.text.startswith("# SIMULATED") and "SIMULATED.csv" in c.headers["content-disposition"] and "simulated_feed" in c.text.splitlines()[1]
    assert all(l.endswith(",yes") for l in c.text.splitlines()[2:])


def test_without_any_feed_the_state_is_could_not_check(client):
    add("PCTEST-1", G1)
    r = build(client)
    assert r["state"] == "Could not check" and r["mine"][0]["feed_state"] == "no feed"


def test_the_feed_can_be_made_only_by_an_approver_or_ca(client):
    assert client.post(f"/api/months/{mid(client)}/supplier-feed/simulate", headers=hdr(client)).status_code == 403


def test_composition_rcm_import_and_unregistered_suppliers_are_never_on_the_chase_list(client):
    a, b, c_, d = add("PCTEST-1", G1), add("PCTEST-2", G2), add("PCTEST-3", G3), add("PCTEST-4", "UNREGISTERED")
    add("PCTEST-5", "")  # an import has no supplier number
    ex = hdr(client)
    assert client.put("/api/suppliers", json={"gstin": G1, "scheme": "composition"}, headers=ex).status_code == 200
    with connect() as conn:
        conn.execute("insert into rcm_result (tenant_id, book_id, kind, source, state) values (1, %s, 'rcm', 'rule table', 'Verified')", (b,))
        conn.execute("insert into rcm_result (tenant_id, book_id, kind, source, state) values (1, %s, 'import', 'customs record', 'Verified')", (c_,))
    r = build(client)
    on = {i["invoices"][0]["invoice_no"] for i in r["mine"]}
    assert on == set()  # every one of them is excluded
    add("PCTEST-6", "29EEEEE4444E1Z5")
    assert {i["invoices"][0]["invoice_no"] for i in build(client)["mine"]} == {"PCTEST-6"}


def test_the_chase_list_is_ranked_by_risk_times_itc_at_stake(client):
    add("PCTEST-1", G1, total=11800, igst=1800)
    add("PCTEST-2", G2, total=118000, igst=18000)
    client.put("/api/suppliers", json={"gstin": G1, "status": "cancelled"}, headers=hdr(client))
    r = build(client)
    order = [i["invoices"][0]["invoice_no"] for i in r["mine"]]
    assert set(order) == {"PCTEST-1", "PCTEST-2"}
    w = {i["invoices"][0]["invoice_no"]: i["risk"] * float(i["at_stake"]) for i in r["mine"]}
    assert order == sorted(order, key=lambda k: -w[k])
    assert next(i for i in r["mine"] if i["supplier_gstin"] == G1)["ask_type"] == "ask_ca"


def test_status_is_verified_only_with_a_named_source(client):
    add("PCTEST-1", G1)
    ex = hdr(client)
    assert client.put("/api/suppliers", json={"gstin": G1, "status": "cancelled"}, headers=ex).json()["status_state"] == "Could not check"
    assert client.put("/api/suppliers", json={"gstin": G1, "status": "cancelled", "source_checked": "portal taxpayer search, seen by A"}, headers=ex).json()["status_state"] == "Verified"
    assert client.put("/api/suppliers", json={"gstin": "00NOBODY"}, headers=ex).status_code == 404


def test_missing_irn_and_missing_eway_bill_are_flagged_with_rules_applied(client):
    add("PCTEST-1", G1, total=118000, irn="")
    add("PCTEST-2", G2, total=118000, irn="IRN123")
    ex = hdr(client)
    client.put("/api/suppliers", json={"gstin": G1, "einvoice_mandated": True}, headers=ex)
    client.put("/api/suppliers", json={"gstin": G2, "einvoice_mandated": True}, headers=ex)
    r = build(client)
    one = next(i for i in r["mine"] if i["supplier_gstin"] == G1)
    assert one["ask_type"] == "issue_irn" and {"flag": "no_irn", "invoices": ["PCTEST-1"]} in one["flags"]
    assert any(f["flag"] == "eway_not_checked" and "Needs CA" in f["why"] for f in one["flags"])  # the threshold is not verified, so it is not guessed
    assert not any(f["flag"] == "no_irn" for f in next(i for i in r["mine"] if i["supplier_gstin"] == G2)["flags"])
    ca = hdr(client, "ca@a.test")
    rid = next(x["id"] for x in client.get("/api/rules", headers=ca).json() if x["key"] == "eway_threshold")
    client.post(f"/api/rules/{rid}/resolve", json={"outcome": "revised", "source_checked": "test", "new_value": {"rupees": 100000}}, headers=ca)
    with connect() as conn:
        conn.execute("insert into eway_bill (tenant_id, supplier_gstin, invoice_no, number) values (1, %s, 'PCTEST-2', '1')", (G2,))
    r = build(client)
    assert {"flag": "no_eway_bill", "invoices": ["PCTEST-1"]} in next(i for i in r["mine"] if i["supplier_gstin"] == G1)["flags"]
    assert not any(f["flag"] == "no_eway_bill" for f in next(i for i in r["mine"] if i["supplier_gstin"] == G2)["flags"])


def test_the_early_alert_day_is_a_tenant_setting_and_the_lists_are_private(client):
    assert client.put("/api/chase/setting", json={"early_alert_day": 30}, headers=hdr(client, "approver@a.test")).status_code == 422
    assert client.put("/api/chase/setting", json={"early_alert_day": 8}, headers=hdr(client)).status_code == 403
    assert client.put("/api/chase/setting", json={"early_alert_day": 8}, headers=hdr(client, "approver@a.test")).status_code == 200
    out = client.post(f"/api/months/{mid(client)}/supplier-feed/simulate", headers=hdr(client, "approver@a.test")).json()
    assert out["as_of"] == "2026-12-08" and "SIMULATED" in out["banner"]
    assert client.get(f"/api/months/{mid(client)}/chase", headers=hdr(client, "executive@b.test")).status_code == 404
