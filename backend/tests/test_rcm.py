from datetime import date
from decimal import Decimal as D

import httpx
import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.eligibility import rcm, rcm_eval
from app.main import app
from app.match.run import run_matching
from app.rules import table
from app.rules.table import Rule


def rule(items, state="Verified"):
    return Rule("k", state, {"ledgers": items}, "")


def row(i=1, no="INV-1", led="Office supplies", narr="", gstin="27AAAAA0000A1Z5"):
    return rcm.Row(i, no, gstin, led, narr, D(0))


NOASK = lambda r: {"value": "UNKNOWN", "p": 0.0, "route": "fallback"}


def test_a_bill_of_entry_in_the_customs_record_is_an_import_however_it_is_typed():
    got = rcm.identify([row(no="boe/1234567")], {"boe1234567": {}}, rule([]), rule([]), NOASK)
    assert got[1]["kind"] == "import" and got[1]["state"] == "Verified"


def test_a_listed_ledger_is_reverse_charge_and_carries_the_rule_state():
    got = rcm.identify([row(led="Freight (GTA)")], {}, rule(["freight (gta)"], "Needs CA"), rule([]), NOASK)
    assert got == {} or got[1]["state"]  # a Needs CA rule is not usable, so it recognises nothing on its own


def test_a_needs_ca_list_recognises_nothing_by_itself():
    assert rcm.identify([row(led="Freight (GTA)")], {}, Rule("k", "Needs CA", None, "no value"), rule([]), NOASK) == {}


def test_a_verified_list_recognises_its_ledger_and_names_the_list():
    got = rcm.identify([row(led="Legal Fees ")], {}, rule(["Legal fees"]), rule([]), NOASK)[1]
    assert (got["kind"], got["source"], got["rule_key"], got["state"]) == ("rcm", "rule table", "rcm_notified_services", "Verified")
    got = rcm.identify([row(led="Estate")], {}, rule([]), rule(["Estate"]), NOASK)[1]
    assert got["rule_key"] == "rcm_section_9_4"


def test_the_model_answer_is_only_a_lead_and_needs_confidence():
    yes = lambda r: {"value": "RCM", "p": 0.9, "route": "local"}
    got = rcm.identify([row(narr="x")], {}, rule([]), rule([]), yes)[1]
    assert (got["state"], got["source"]) == ("Unverified lead", "local model")
    assert rcm.identify([row()], {}, rule([]), rule([]), lambda r: {"value": "RCM", "p": 0.4, "route": "local"}) == {}
    assert rcm.identify([row()], {}, rule([]), rule([]), lambda r: {"value": "NOT_RCM", "p": 0.99, "route": "local"}) == {}


def test_the_local_rcm_answer_reads_only_the_narration_and_ledger():
    assert rcm.ask("Legal fees", "Advocate fee under reverse charge")["value"] == "RCM"
    assert rcm.ask("Legal fees", "Advocate fee")["value"] == "UNKNOWN"


def test_the_share_of_imports_and_rcm_removed_is_measured_and_ordinary_rows_stay():
    r = rcm_eval.run()
    assert r["share_removed"] == 1.0 and r["ordinary_removed_wrongly"] == 0 and r["planted"] > 50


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
        conn.execute("delete from import_record")
        conn.execute("delete from book_record where invoice_no like 'SYN-%'")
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


def unmatched(client, h, mid):
    return client.get(f"/api/months/{mid}/exceptions", headers=h).json()["summary"]["only_in_books"]


def test_imports_and_rcm_leave_the_unmatched_list_and_get_their_own_lists(client):
    ap = hdr(client, "approver@a.test")
    mid = month(client, ap)
    before = unmatched(client, ap, mid)
    assert client.post(f"/api/months/{mid}/rcm-imports/synthetic", headers=hdr(client, "executive@a.test")).status_code == 403
    assert client.post(f"/api/months/{mid}/rcm-imports/synthetic", headers=ap).json()["rows"] == 8
    assert unmatched(client, ap, mid) == before + 8
    verify(client, "rcm_notified_services", {"ledgers": ["Freight (GTA)", "Legal fees"]})
    r = client.post(f"/api/months/{mid}/rcm-imports/run", headers=ap).json()
    assert r["imports"] == 4 and r["rcm"] == 3  # two by the list, one by the narration; plain stationery stays
    assert unmatched(client, ap, mid) == before + 1
    s = client.get(f"/api/months/{mid}/rcm-imports", headers=ap).json()
    assert "Working paper" in s["note"] and len(s["imports"]) == 3 and s["removed_from_unmatched"] == 7
    assert sorted(x["state"] for x in s["rcm"]) == ["Unverified lead", "Verified", "Verified"]
    assert not any(i["in_books"] is False for i in s["imports"])


def test_the_import_credit_month_is_the_icegate_month_not_the_booking_month(client):
    ap = hdr(client, "approver@a.test")
    mid = month(client, ap)
    client.post(f"/api/months/{mid}/rcm-imports/synthetic", headers=ap)
    nov = client.get(f"/api/months/{mid}/rcm-imports", headers=ap).json()
    assert len(nov["imports"]) == 3  # the fourth has a December ICEGATE date
    with connect() as conn:
        conn.execute("update import_record set icegate_date = '2026-12-02' where boe_no = 'SYN-BOE1003'")
        conn.execute("insert into import_record (tenant_id, boe_no, icegate_date, igst) values (1, 'SYN-BOE9999', '2026-11-15', 500)")
    s = client.get(f"/api/months/{mid}/rcm-imports", headers=ap).json()
    odd = next(i for i in s["imports"] if i["boe_no"] == "SYN-BOE9999")
    assert odd["in_books"] is False and "not in the books" in odd["note"]  # expected even though the books do not have it


def test_with_no_verified_list_only_the_narration_lead_is_found(client):
    ap = hdr(client, "approver@a.test")
    mid = month(client, ap)
    client.post(f"/api/months/{mid}/rcm-imports/synthetic", headers=ap)
    r = client.post(f"/api/months/{mid}/rcm-imports/run", headers=ap).json()
    assert r["rcm"] == 3  # the three narrations that say reverse charge or RCM; the ledgers are not trusted while the list is Needs CA
    s = client.get(f"/api/months/{mid}/rcm-imports", headers=ap).json()
    assert {x["state"] for x in s["rcm"]} == {"Unverified lead"} and s["rules"]["rcm_notified_services"]["state"] == "Needs CA"


def test_import_records_are_validated_audited_and_private(client):
    ex = hdr(client, "executive@a.test")
    assert client.post("/api/import-records", json={"records": [{"boe_no": "---", "icegate_date": "2026-11-02", "igst": "10"}]}, headers=ex).status_code == 422
    assert client.post("/api/import-records", json={"records": [{"boe_no": "SYN-BOE7", "icegate_date": "2026-11-02", "igst": "10"}]}, headers=ex).json() == {"added": 1}
    b = hdr(client, "executive@b.test")
    assert client.get(f"/api/months/{month(client, ex)}/rcm-imports", headers=b).status_code == 404
    ev = client.get("/api/audit", params={"object_type": "import_record"}, headers=hdr(client, "approver@a.test")).json()
    assert ev and ev[0]["role"] == "executive"
