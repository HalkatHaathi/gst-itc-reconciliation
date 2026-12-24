from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.leakage import ageing, guard
from app.main import app
from app.match.exact import match
from app.match.run import run_matching
from app.rules import table
from app.world import full

SECTION = "section_16_4_deadline"
THRESHOLD = "claim_comparison_threshold"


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
        conn.execute("delete from carry_item")
        conn.execute("delete from month where period = '2026-12'")
        conn.execute("delete from rule")
        table.seed(conn)
        run_matching(conn, 1)  # tests below edit match results; put the shared dev data back


def hdr(client, email):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def verify(client, key, value):
    rid = next(r["id"] for r in client.get("/api/rules", headers=hdr(client, "ca@a.test")).json() if r["key"] == key)
    r = client.post(f"/api/rules/{rid}/resolve", json={"outcome": "revised", "source_checked": "test source", "new_value": value}, headers=hdr(client, "ca@a.test"))
    assert r.status_code == 200, r.text


def month_id(client, h, period="2026-11"):
    return next(m["id"] for m in client.get("/api/months", headers=h).json() if m["period"] == period)


# ---- the guard ----

def item(i, status, claimed, supported, inv="X", d=date(2026, 11, 5)):
    return guard.Item(i, inv + str(i), "27AAAAA0000A1Z5", d, D(claimed), status, D(supported))


def test_excess_is_claimed_minus_supported_and_names_the_invoices_that_cause_it():
    items = [item(1, "reconciled", "100.00", "100.00"), item(2, "mismatched", "118.00", "100.00"), item(3, "only_in_books", "50.50", "0"),
             item(4, "only_in_books", "50.50", "0"), item(5, "mismatch_in_period", "9.99", "0")]
    g = guard.compute(items, unclaimed_on_portal=D("7.25"))
    assert (g["claimed"], g["supported"], g["excess"]) == ("328.99", "200.00", "128.99")
    assert [i["book_id"] for i in g["invoices"]] == [3, 4, 2, 5]  # biggest first, ties by id
    assert {i["book_id"]: i["excess"] for i in g["invoices"]} == {2: "18.00", 3: "50.50", 4: "50.50", 5: "9.99"}
    assert g["unclaimed_on_portal"] == "7.25"
    assert sum(D(i["excess"]) for i in g["invoices"]) == D(g["excess"])


def test_the_guard_never_goes_negative_when_the_portal_offers_more_than_was_claimed():
    g = guard.compute([item(1, "mismatched", "80.00", "80.00")])
    assert g["excess"] == "0.00" and g["invoices"] == []


def oracle(world):
    """Excess per period worked out straight from the raw rows by exact key, without the matcher."""
    portal = {(p["ctin"], p["inum"], p["period"]): p for p in world["portal"]}
    seen, out = set(), {}
    tax = lambda r: D(r["igst"]) + D(r["cgst"]) + D(r["sgst"])
    for b in world["register"]:
        k = (b["supplier_gstin"], b["invoice_no"], b["period"])
        p = portal.get(k)
        ok = p is not None and p["itcavl"] == "Y" and k not in seen
        seen.add(k)
        out[b["period"]] = out.get(b["period"], D(0)) + tax(b) - (min(tax(b), tax(p)) if ok else D(0))
    return out


@pytest.mark.parametrize("profile", sorted(full.PROFILES))
def test_the_guard_finds_the_excess_within_one_rupee_on_every_synthetic_month(profile):
    w = full.build_tenant(profile, seed=101, n=200)
    books, portal = full.to_recs(w)
    results = match(books, portal)
    avail = {p["id"]: p["itcavl"] == "Y" for p in w["portal"]}
    expected = oracle(w)
    assert len(expected) == 6
    for period, want in expected.items():
        got = guard.from_memory(books, portal, results, avail, period)
        assert abs(D(got["excess"]) - want) <= 1, (profile, period, got["excess"], want)
        assert want > 0  # every month really has something to find


def test_a_portal_record_marked_not_available_supports_nothing():
    g = guard.compute([item(1, "reconciled", "100.00", "0")])
    assert g["excess"] == "100.00"


# ---- the claim-comparison threshold is a rule-table value ----

def test_the_flag_needs_a_verified_threshold_and_says_so_until_then(client):
    h = hdr(client, "executive@a.test")
    g = client.get(f"/api/months/{month_id(client, h)}/guard", headers=h).json()
    assert D(g["excess"]) > 0 and g["flag"] is None and g["threshold_rule"]["state"] == "Needs CA"
    verify(client, THRESHOLD, {"rupees": "1"})
    g = client.get(f"/api/months/{month_id(client, h)}/guard", headers=h).json()
    assert g["threshold_rule"]["state"] == "Verified" and g["flag"] is True
    with connect() as conn:  # a Verified row cannot be resolved again, so change the value directly
        conn.execute("update rule set value = %s where key = %s", ('{"rupees": "99999999"}', THRESHOLD))
    assert client.get(f"/api/months/{month_id(client, h)}/guard", headers=h).json()["flag"] is False


def test_the_guard_agrees_with_the_database_state_of_the_demo_month(client):
    h = hdr(client, "executive@a.test")
    g = client.get(f"/api/months/{month_id(client, h)}/guard", headers=h).json()
    with connect() as conn:
        claimed = conn.execute("select sum(igst + cgst + sgst) as t from book_record b where tenant_id = 1 and period = '2026-11'").fetchone()["t"]
    assert D(g["claimed"]) == claimed and D(g["claimed"]) - D(g["supported"]) == D(g["excess"])


# ---- ageing against the deadline rule ----

AT_RISK = [
    ageing.AtRisk(1, date(2024, 10, 15), D("100.00")),   # invoiced in FY 2024-25
    ageing.AtRisk(2, date(2026, 6, 10), D("200.00")),    # FY 2026-27
    ageing.AtRisk(3, date(2026, 2, 1), D("300.00")),     # FY 2025-26
    ageing.AtRisk(4, date(2026, 3, 31), D("50.00")),     # last day of FY 2025-26
    ageing.AtRisk(5, date(2026, 4, 1), D("25.00")),      # first day of FY 2026-27
]
AS_OF = date(2026, 11, 30)


def test_without_a_verified_deadline_the_view_ages_the_items_and_shows_needs_ca():
    v = ageing.build(AT_RISK, AS_OF, table.Rule(SECTION, "Needs CA", None, "not settled"))
    assert v["deadline_rule"]["state"] == "Needs CA" and v["lapsed"] is None and v["due_within_30_days"] is None
    assert v["total"] == "675.00" and sum(b["count"] for b in v["buckets"]) == 5
    assert all(i["deadline"] is None and i["days_left"] is None for i in v["items"])


def test_with_a_verified_deadline_each_item_gets_its_date_countdown_and_lapse():
    v = ageing.build(AT_RISK, AS_OF, table.Rule(SECTION, "Verified", {"month": 11, "day": 30}, ""))
    by = {i["book_id"]: i for i in v["items"]}
    assert by[1]["deadline"] == "2025-11-30" and by[1]["days_left"] < 0
    assert by[3]["deadline"] == by[4]["deadline"] == "2026-11-30" and by[3]["days_left"] == 0   # due today, not lapsed
    assert by[2]["deadline"] == by[5]["deadline"] == "2027-11-30" and by[2]["days_left"] == 365
    assert v["lapsed"] == {"count": 1, "amount": "100.00"}
    assert v["due_within_30_days"] == {"count": 2, "amount": "350.00"}


def test_an_unusable_deadline_value_is_treated_as_not_verified():
    v = ageing.build(AT_RISK, AS_OF, table.Rule(SECTION, "Verified", "nonsense", ""))
    assert v["lapsed"] is None and "usable" in v["deadline_rule"]["reason"].lower()


def test_leakage_endpoint_reports_the_rule_state_and_totals_match_the_guard(client):
    h = hdr(client, "executive@a.test")
    mid = month_id(client, h)
    v = client.get(f"/api/months/{mid}/leakage", headers=h).json()
    g = client.get(f"/api/months/{mid}/guard", headers=h).json()
    assert v["deadline_rule"]["state"] == "Standard rule" and v["lapsed"] is not None
    assert v["total"] == g["excess"]
    verify(client, SECTION, {"month": 11, "day": 30})
    v2 = client.get(f"/api/months/{mid}/leakage", headers=h).json()
    assert v2["deadline_rule"]["state"] == "Verified" and v2["lapsed"] is not None and v2["total"] == v["total"]


# ---- carry-forward ----

def test_carry_forward_items_keep_their_month_of_origin_and_resolve_when_matched(client):
    h = hdr(client, "executive@a.test")
    nov = month_id(client, h)
    assert client.post(f"/api/months/{nov}/carry-forward", headers=h).status_code == 200
    first = client.get("/api/carry-forward", headers=h).json()
    assert first["items"] and {i["origin_period"] for i in first["items"]} == {"2026-11"} and all(i["months_carried"] == 0 for i in first["items"])
    with connect() as conn:
        tid = conn.execute("select id from tenant where name = 'Demo A'").fetchone()["id"]
        conn.execute("insert into month (tenant_id, period, status, invoice_count) values (%s, '2026-12', 'open', 0)", (tid,))
    dec = month_id(client, h, "2026-12")
    assert client.post(f"/api/months/{dec}/carry-forward", headers=h).status_code == 200
    again = client.get("/api/carry-forward", headers=h).json()
    assert len(again["items"]) == len(first["items"])
    assert {i["origin_period"] for i in again["items"]} == {"2026-11"} and {i["last_period"] for i in again["items"]} == {"2026-12"}
    assert all(i["months_carried"] == 1 for i in again["items"])
    gone = again["items"][0]["book_id"]
    with connect() as conn:
        conn.execute("update match_status set status = 'reconciled' where side = 'book' and record_id = %s", (gone,))
    client.post(f"/api/months/{dec}/carry-forward", headers=h)
    final = client.get("/api/carry-forward", headers=h).json()
    assert gone not in [i["book_id"] for i in final["items"]] and final["resolved"] == 1
    # putting the status back for the shared dev database
    client.post(f"/api/months/{nov}/carry-forward", headers=h)


def test_carry_forward_counts_down_to_the_standard_deadline(client):
    h = hdr(client, "executive@a.test")
    client.post(f"/api/months/{month_id(client, h)}/carry-forward", headers=h)
    got = client.get("/api/carry-forward", headers=h).json()["items"]
    assert all(isinstance(i["days_left"], int) for i in got)


def test_other_tenants_cannot_see_or_roll_this_tenants_month(client):
    a = hdr(client, "executive@a.test")
    mid = month_id(client, a)
    b = hdr(client, "executive@b.test")
    assert client.get(f"/api/months/{mid}/guard", headers=b).status_code == 404
    assert client.get(f"/api/months/{mid}/leakage", headers=b).status_code == 404
    assert client.post(f"/api/months/{mid}/carry-forward", headers=b).status_code == 404
    client.post(f"/api/months/{mid}/carry-forward", headers=a)
    assert client.get("/api/carry-forward", headers=b).json()["items"] == []


def test_the_numbers_are_computed_by_rules_alone():
    src = "\n".join(p.read_text() for p in (Path(guard.__file__).parent).glob("*.py"))
    assert "slots" not in src and "system1" not in src and "llm" not in src.replace("llm_", "")


def test_signing_off_an_older_month_again_does_not_turn_the_carry_ledger_back(client):
    h = hdr(client, "executive@a.test")
    nov = month_id(client, h)
    client.post(f"/api/months/{nov}/carry-forward", headers=h)
    with connect() as conn:
        conn.execute("insert into month (tenant_id, period, status, invoice_count) values ((select id from tenant where name = 'Demo A'), '2026-12', 'open', 0)")
    client.post(f"/api/months/{month_id(client, h, '2026-12')}/carry-forward", headers=h)
    client.post(f"/api/months/{nov}/carry-forward", headers=h)  # November reopened and signed off again
    items = client.get("/api/carry-forward", headers=h).json()["items"]
    assert items and {i["last_period"] for i in items} == {"2026-12"} and all(i["months_carried"] == 1 for i in items)
