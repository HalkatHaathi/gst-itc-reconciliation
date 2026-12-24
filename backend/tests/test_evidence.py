import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.main import app
from app.match.run import run_matching
from app.notice import evidence
from app.rules import table

G = "29BBBBB1111B1Z5"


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
        for t in ("notice", "exhibit", "payment", "bank_line", "eway_bill", "supplier"):
            conn.execute(f"delete from {t}")
        conn.execute("delete from intake_file where sha256 like 'evtest%'")
        conn.execute("delete from book_record where invoice_no like 'EVTEST-%'")
        conn.execute("delete from rule")
        table.seed(conn)
        run_matching(conn, 1)


def hdr(client, email="executive@a.test"):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def book(no, gstin=G):
    with connect() as conn:
        n = conn.execute("select coalesce(max(row_no), 0) + 1 as n from book_record where tenant_id = 1 and period = '2026-11'").fetchone()["n"]
        i = conn.execute("insert into book_record (tenant_id, period, row_no, supplier_name, supplier_gstin, invoice_no, invoice_date, taxable, igst, cgst, sgst, total, ledger)"
                         " values (1, '2026-11', %s, 'Evidence Test Supplier', %s, %s, '2026-11-05', 10000, 1800, 0, 0, 11800, 'Goods') returning id", (n, gstin, no)).fetchone()["id"]
        run_matching(conn, 1)
    return i


def notice(client):
    mid = next(m["id"] for m in client.get("/api/months", headers=hdr(client)).json() if m["period"] == "2026-11")
    nid = client.post("/api/notices", json={"type": "DRC-01C", "month_id": mid, "head": "total"}, headers=hdr(client)).json()["id"]
    client.post(f"/api/notices/{nid}/recompute", headers=hdr(client))
    return nid


def mine(client, nid):
    r = client.get(f"/api/notices/{nid}/evidence", headers=hdr(client)).json()
    return {i["invoice_no"]: i for i in r["invoices"] if i["invoice_no"].startswith("EVTEST-")}, r


def test_the_pack_needs_the_recompute_first(client):
    mid = next(m["id"] for m in client.get("/api/months", headers=hdr(client)).json() if m["period"] == "2026-11")
    nid = client.post("/api/notices", json={"type": "DRC-01C", "month_id": mid, "head": "total"}, headers=hdr(client)).json()["id"]
    assert client.get(f"/api/notices/{nid}/evidence", headers=hdr(client)).status_code == 409


def test_the_gap_list_matches_the_planted_missing_exhibits(client):
    a, b, c = book("EVTEST-A"), book("EVTEST-B"), book("EVTEST-C")
    with connect() as conn:
        conn.execute("insert into eway_bill (tenant_id, supplier_gstin, invoice_no, number) values (1, %s, 'EVTEST-A', '111')", (G,))
        conn.execute("insert into payment (tenant_id, book_id, paid_on, amount, source) values (1, %s, '2026-11-10', 11800, 'bank_line')", (a,))
        conn.execute("insert into payment (tenant_id, book_id, paid_on, amount, source) values (1, %s, '2026-11-10', 11800, 'ledger')", (b,))
    ex = hdr(client)
    for k, ref in (("receipt", "GRN-77"),):
        assert client.post("/api/evidence/link", json={"book_id": a, "kind": k, "ref": ref}, headers=ex).status_code == 200
    client.put("/api/suppliers", json={"gstin": G, "status": "active", "source_checked": "portal search, seen by A"}, headers=ex)
    nid = notice(client)
    got, r = mine(client, nid)
    planted = {"EVTEST-A": {"tax_invoice", "gstr2b_row"},
               "EVTEST-B": {"tax_invoice", "gstr2b_row", "payment", "delivery", "receipt"},  # a ledger-only payment is a lead, not proof
               "EVTEST-C": {"tax_invoice", "gstr2b_row", "payment", "delivery", "receipt"}}
    assert {k: set(v["missing"]) for k, v in got.items()} == planted
    gl = {(g["invoice_no"], g["kind"]) for g in r["gaps"] if g["invoice_no"].startswith("EVTEST-")}
    assert gl == {(k, m) for k, v in planted.items() for m in v}
    assert next(g for g in r["gaps"] if g["invoice_no"] == "EVTEST-B" and g["kind"] == "payment")["why"] == "only an Unverified lead exists"
    assert "does not say the evidence is enough" in r["note"]


def test_every_exhibit_shows_source_and_state_and_loose_finds_stay_leads_until_a_person_links_them(client):
    a = book("EVTEST-A")
    with connect() as conn:
        conn.execute("insert into eway_bill (tenant_id, supplier_gstin, invoice_no, number) values (1, %s, 'evtest/a', '222')", (G,))  # same invoice written differently
        bid = conn.execute("insert into bank_line (tenant_id, line_date, amount, narration, suggested_book_id) values (1, '2026-11-10', 11800, 'NEFT', %s) returning id", (a,)).fetchone()["id"]
    nid = notice(client)
    got, _ = mine(client, nid)
    exs = got["EVTEST-A"]["exhibits"]
    assert all(e["source"] and e["state"] in ("Verified", "Unverified lead") for e in exs)
    assert {(e["kind"], e["state"]) for e in exs} == {("delivery", "Unverified lead"), ("payment", "Unverified lead")}
    assert {"delivery", "payment"} <= set(got["EVTEST-A"]["missing"])
    ex = hdr(client)
    assert client.post("/api/evidence/link", json={"book_id": a, "kind": "payment", "ref": f"bank_line:{bid}"}, headers=ex).json()["state"] == "Verified"
    assert client.post("/api/evidence/link", json={"book_id": a, "kind": "delivery", "ref": "eway:222"}, headers=ex).status_code == 200
    got, _ = mine(client, nid)
    assert {(e["kind"], e["state"]) for e in got["EVTEST-A"]["exhibits"]} == {("delivery", "Verified"), ("payment", "Verified")}
    assert not {"delivery", "payment"} & set(got["EVTEST-A"]["missing"])
    assert client.post("/api/evidence/link", json={"book_id": a, "kind": "payment", "ref": f"bank_line:{bid}"}, headers=ex).status_code == 409


def test_linking_checks_that_the_thing_exists_and_belongs_to_the_company(client):
    a = book("EVTEST-A")
    ex = hdr(client)
    assert client.post("/api/evidence/link", json={"book_id": a, "kind": "payment", "ref": "bank_line:999999"}, headers=ex).status_code == 422
    assert client.post("/api/evidence/link", json={"book_id": a, "kind": "delivery", "ref": "eway:nope"}, headers=ex).status_code == 422
    assert client.post("/api/evidence/link", json={"book_id": a, "kind": "receipt", "ref": "GRN-1"}, headers=hdr(client, "executive@b.test")).status_code == 404
    assert client.post("/api/evidence/link", json={"book_id": a, "kind": "bogus", "ref": "x"}, headers=ex).status_code == 422


def test_a_bill_photo_is_a_verified_tax_invoice_exhibit_and_goes_in_the_folder(client):
    a = book("EVTEST-A")
    png = b"\x89PNG\r\n\x1a\nfake"
    with connect() as conn:
        fid = conn.execute("insert into intake_file (tenant_id, name, kind, sha256, period) values (1, 'ev.png', 'image', 'evtest1', '2026-11') returning id").fetchone()["id"]
        iid = conn.execute("insert into intake_image (tenant_id, file_id, media_type, sha256, data) values (1, %s, 'image/png', 'evtest1', %s) returning id", (fid, png)).fetchone()["id"]
        conn.execute("insert into intake_row (file_id, tenant_id, row_no, raw, record, state, book_id) values (%s, 1, 1, %s, '{}', 'accepted', %s)", (fid, '{"image_id": %d, "test": "evidence"}' % iid, a))
    nid = notice(client)
    got, _ = mine(client, nid)
    assert ("tax_invoice", "Verified") in {(e["kind"], e["state"]) for e in got["EVTEST-A"]["exhibits"]} and "tax_invoice" not in got["EVTEST-A"]["missing"]
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/notices/{nid}/evidence.zip", headers=hdr(client)).content))
    names = z.namelist()
    assert {"INDEX.csv", "GAPS.csv", "README.txt"} <= set(names) and any(n.endswith("/bill.png") for n in names) and any(n.endswith("/summary.txt") for n in names)
    assert b"fake" in next(z.read(n) for n in names if n.endswith("bill.png"))
    assert "MISSING" in z.read("INDEX.csv").decode() and "does not say" in z.read("README.txt").decode()


def test_the_pack_is_private_and_the_export_is_audited(client):
    book("EVTEST-A")
    nid = notice(client)
    b = hdr(client, "executive@b.test")
    assert client.get(f"/api/notices/{nid}/evidence", headers=b).status_code == 404
    assert client.get(f"/api/notices/{nid}/evidence.zip", headers=b).status_code == 404
    client.get(f"/api/notices/{nid}/evidence.zip", headers=hdr(client))
    with connect() as conn:
        assert conn.execute("select count(*)::int as n from audit_event where action = 'evidence.export'").fetchone()["n"] >= 1


def test_unit_key_ignores_punctuation_and_case():
    assert evidence._key("EV/Test-1") == evidence._key("evtest 1")
