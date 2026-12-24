from datetime import date
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.main import app
from app.notice import evalset, rules
from app.rules import table


# ---- arithmetic (unit tests) ----

def test_cumulative_nets_credit_offered_on_the_portal_against_credit_claimed_without_support():
    rows = [{"claimed": "100.00", "supported": "60.00", "excess": "40.00", "unclaimed": "0.00"},
            {"claimed": D("50.00"), "supported": D("50.00"), "excess": "0.00", "unclaimed": "30.00"}]
    c = rules.cumulative(rows)
    assert c == {"claimed": "150.00", "supported": "110.00", "excess": "40.00", "unclaimed_on_portal": "30.00", "net_excess": "10.00"}
    assert rules.cumulative([{"claimed": 0, "supported": 0, "excess": 0, "unclaimed": 5}])["net_excess"] == "0.00"  # never negative
    assert rules.cumulative([])["claimed"] == "0.00"


def test_months_gaps_and_belonging():
    assert rules.months_up_to(["2026-09", "2026-06", "2026-12"], "2026-10") == ["2026-06", "2026-09"]
    assert rules.gaps(["2026-06", "2026-09", "2026-10"], "2026-10") == ["2026-07", "2026-08"]
    assert rules.gaps(["2026-11", "2027-02"], "2027-02") == ["2026-12", "2027-01"]
    assert rules.gaps([], "2026-10") == []
    assert rules.belongs_to(date(2026, 8, 30), "2026-09") == "2026-09" and rules.belongs_to(date(2026, 8, 30), None) == "2026-08"


def test_attribution_says_where_the_invoice_is():
    row = {"book_id": 1, "invoice_date": "2026-08-30", "invoice_no": "A"}
    other = rules.attribute([row], "2026-10", {1: "2026-09"})[0]
    assert other["belongs_to"] == "2026-09" and "different month" in other["what"]
    none = rules.attribute([row], "2026-10", {})[0]
    assert none["belongs_to"] == "2026-08" and "Not on the portal" in none["what"]
    same = rules.attribute([row], "2026-10", {1: "2026-10"})[0]
    assert same["belongs_to"] == "2026-10" and "less credit" in same["what"]


def test_countdown_arithmetic():
    assert rules.deadline_from(date(2026, 12, 30), 7) == date(2027, 1, 6)
    assert rules.days_left(date(2026, 12, 25), date(2026, 12, 20)) == 5
    assert rules.days_left(date(2026, 12, 20), date(2026, 12, 20)) == 0
    assert rules.days_left(date(2026, 12, 18), date(2026, 12, 20)) == -2


def test_the_explaining_set_is_scored_on_planted_notices():
    r = evalset.run(n=200)
    assert r["synthetic"] and r["notices"] == 24 and r["invoices_that_explain"] > 300
    assert r["precision"] == 1.0 and r["recall"] == 1.0
    assert r["planted_cross_month_invoices"] > 10 and r["belongs_to_month_correct"] == 1.0
    assert r["rows_not_adding_to_total"] == "0"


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
        conn.execute("delete from notice")
        conn.execute("delete from rule")
        table.seed(conn)


def hdr(client, email="executive@a.test"):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def month(client):
    return next(m["id"] for m in client.get("/api/months", headers=hdr(client)).json() if m["period"] == "2026-11")


def make(client, **kw):
    body = {"type": "DRC-01C", "month_id": month(client), "head": "total", **kw}
    return client.post("/api/notices", json=body, headers=hdr(client))


def test_an_unsupported_notice_type_is_refused_and_nothing_is_recorded(client):
    r = make(client, type="DRC-07")
    assert r.status_code == 409 and "not supported" in r.json()["detail"]
    assert client.get("/api/notices", headers=hdr(client)).json() == []


def test_the_recompute_matches_the_guard_month_by_month_and_attributes_invoices(client):
    nid = make(client).json()["id"]
    r = client.post(f"/api/notices/{nid}/recompute", headers=hdr(client)).json()
    guard = client.get(f"/api/months/{month(client)}/guard", headers=hdr(client)).json()
    last = r["months"][-1]
    assert last["period"] == "2026-11" and last["excess"] == guard["excess"] and last["claimed"] == guard["claimed"]
    assert [m["period"] for m in r["months"]] == sorted(m["period"] for m in r["months"])
    assert r["total"]["excess"] == f"{sum(D(m['excess']) for m in r['months']):.2f}"
    assert sum(D(i["excess"]) for i in r["invoices"]) == D(last["excess"])
    assert all({"belongs_to", "what", "invoice_no"} <= set(i) for i in r["invoices"]) and "not advice" in r["note"]
    got = client.get(f"/api/notices/{nid}", headers=hdr(client)).json()
    assert got["recomputed"] and len(got["months"]) == len(r["months"]) and got["total"] == r["total"]


def test_a_tax_head_recomputes_that_head_only_and_the_heads_add_up(client):
    out = {}
    for h in ("igst", "cgst", "sgst", "total"):
        nid = make(client, head=h).json()["id"]
        out[h] = client.post(f"/api/notices/{nid}/recompute", headers=hdr(client)).json()["months"][-1]
    for k in ("claimed", "supported", "excess"):
        assert sum(D(out[h][k]) for h in ("igst", "cgst", "sgst")) == D(out["total"][k]), k
    assert make(client, head="vat").status_code == 422


def test_the_difference_from_the_stated_amount_is_shown(client):
    nid = make(client, stated_excess="1000.00").json()["id"]
    r = client.post(f"/api/notices/{nid}/recompute", headers=hdr(client)).json()
    assert r["stated_excess"] == "1000.00" and r["difference_from_notice"] == f"{D(r['months'][-1]['excess']) - 1000:.2f}"


def test_the_countdown_uses_the_notice_deadline_or_a_verified_rule_and_otherwise_says_so(client):
    r = make(client, deadline=str(date.today().replace(year=date.today().year + 1))).json()
    assert r["days_left"] > 300 and "days left" in r["countdown"] and r["deadline_source"] == "from the notice" and not r["overdue"]
    past = make(client, deadline="2020-01-01").json()
    assert past["overdue"] and past["days_left"] < 0 and "past the reply deadline" in past["countdown"]
    s = make(client, served_on="2026-12-01").json()
    assert s["days_left"] is None and "Could not check" in s["countdown"]  # the reply period is still Needs CA
    ca = hdr(client, "ca@a.test")
    rid = next(x["id"] for x in client.get("/api/rules", headers=ca).json() if x["key"] == "notice_reply_days")
    client.post(f"/api/rules/{rid}/resolve", json={"outcome": "revised", "source_checked": "test", "new_value": {"days": 7}}, headers=ca)
    s = make(client, served_on="2026-12-01").json()
    assert str(s["deadline"]) == "2026-12-08" and s["deadline_source"] == "rule table (Verified)"


def test_notices_are_private_and_recompute_is_audited(client):
    nid = make(client).json()["id"]
    b = hdr(client, "executive@b.test")
    assert client.get(f"/api/notices/{nid}", headers=b).status_code == 404
    assert client.post(f"/api/notices/{nid}/recompute", headers=b).status_code == 404
    assert client.get("/api/notices", headers=b).json() == []
    client.post(f"/api/notices/{nid}/recompute", headers=hdr(client))
    with connect() as conn:
        assert conn.execute("select count(*)::int as n from audit_event where action = 'notice.recompute'").fetchone()["n"] >= 1
