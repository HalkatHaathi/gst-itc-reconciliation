import base64

import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.gstin import make_gstin
from app.intake import photo_eval, vision
from app.main import app
from app.match.run import run_matching

G = make_gstin("27", "AAAAA0000A")
PNG = b"\x89PNG\r\n\x1a\n" + b"fake image bytes "


def b64(extra=b""):
    return base64.b64encode(PNG + extra).decode()


def fields(**over):
    base = dict(supplier_name="Shree Traders", supplier_gstin=G, invoice_no="PTEST-1", invoice_date="05-11-2026", taxable="1000.00", igst="0.00", cgst="90.00", sgst="90.00", total="1180.00")
    base.update(over)
    return {f: {"value": v, "confidence": 0.95, "page": 1, "bbox": [0.1, 0.2, 0.3, 0.05]} for f, v in base.items()}


# ---- reading, checks and trust ----

def test_a_models_answer_is_cleaned_to_a_fixed_shape():
    got = vision.clean({"supplier_gstin": {"value": " 27X ", "confidence": 2, "bbox": [0, 0, 2, 1]}, "invoice_no": "A-1", "taxable": None})
    assert got["supplier_gstin"] == {"value": "27X", "confidence": 0.0, "page": 1, "bbox": None}  # out-of-range numbers are not trusted
    assert got["invoice_no"]["value"] == "A-1" and got["taxable"]["value"] is None and set(got) == set(vision.FIELDS)


def test_a_clean_invoice_has_no_problems_and_keeps_the_models_confidence():
    f = fields()
    assert all(v == [] for v in vision.validate(f).values())
    assert vision.trust(f, vision.validate(f))["total"] == 0.95


def test_a_bad_checksum_or_arithmetic_collapses_trust_even_when_the_model_is_sure():
    f = fields(supplier_gstin=G[:-1] + ("A" if G[-1] != "A" else "B"))
    assert "gstin_invalid" in vision.validate(f)["supplier_gstin"] and vision.trust(f, vision.validate(f))["supplier_gstin"] == 0.2
    f = fields(total="1500.00")
    bad = vision.validate(f)
    assert all("total_mismatch" in bad[a] for a in vision.AMOUNTS) and vision.trust(f, bad)["taxable"] == 0.2  # it cannot say which amount is wrong
    assert vision.trust(f, bad)["invoice_no"] == 0.95


def test_a_field_the_model_could_not_read_is_a_problem():
    assert vision.validate(fields(invoice_no=None))["invoice_no"] == ["not_read"]


def test_a_blank_tax_head_is_zero_only_when_the_total_closes_without_it():
    f = fields(igst=None)
    f["igst"]["confidence"] = 0.0
    assert vision.validate(f)["igst"] == [] and vision.trust(f, vision.validate(f))["igst"] == 0.95
    f = fields(sgst=None)  # a head that was printed but missed: the sum no longer closes
    assert "not_read" in vision.validate(f)["sgst"]
    assert "not_read" in vision.validate(fields(igst=None, total=None))["igst"]


def test_the_review_curve_and_per_field_accuracy_are_reported_with_the_three_baselines():
    r = photo_eval.run(n=300)
    assert set(r["field_accuracy"]) == {"classic OCR plus regex", "vision alone", "vision with checks and review"}
    assert r["synthetic"] and "not how accurate any real vision model is" in r["note"]
    for f in vision.FIELDS:
        a = r["field_accuracy"]
        assert a["vision alone"][f] > a["classic OCR plus regex"][f] and a["vision with checks and review"][f] > a["vision alone"][f]
    c = r["curve_with_checks"]
    assert c[0]["missed_error_rate"] == 1.0 and c[-1]["missed_error_rate"] < c[0]["missed_error_rate"]
    assert all(x["missed_error_rate"] >= y["missed_error_rate"] for x, y in zip(c, c[1:]))
    assert c[4]["missed_error_rate"] < r["curve_confidence_only"][4]["missed_error_rate"]  # at a fifth reviewed, the checks catch more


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
        conn.execute("delete from intake_image")
        conn.execute("delete from intake_file")
        conn.execute("delete from book_record where invoice_no like 'PTEST-%'")
        conn.execute("update month set invoice_count = (select count(*) from book_record b where b.tenant_id = month.tenant_id and b.period = month.period) where tenant_id = 1")
        run_matching(conn, 1)


def hdr(client, email="executive@a.test"):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def send(client, monkeypatch, f, extra=b"", who="executive@a.test", doc="tax_invoice"):
    monkeypatch.setattr(vision, "read_image", lambda conn, t, media, data: {"fields": vision.clean({k: v for k, v in f.items()}), "document_type": doc, "model_version": "test-model"})
    return client.post("/api/intake/photo", json={"name": "bill.png", "period": "2026-11", "base64": b64(extra)}, headers=hdr(client, who))


def books():
    with connect() as conn:
        return conn.execute("select count(*) as n from book_record where invoice_no like 'PTEST-%'").fetchone()["n"]


def test_a_trusted_and_consistent_photo_reaches_the_books(client, monkeypatch):
    r = send(client, monkeypatch, fields())
    assert r.status_code == 200 and r.json()["state"] == "clean" and books() == 1


def test_a_failing_or_low_trust_field_never_reaches_matching_unreviewed(client, monkeypatch):
    f = fields(total="1500.00")
    r = send(client, monkeypatch, f).json()
    assert r["state"] == "review" and books() == 0 and any(x.startswith("low_trust") or x == "total_mismatch" for x in r["flags"])
    f = fields(invoice_no="PTEST-2")
    f["invoice_date"]["confidence"] = 0.5  # valid, but the model is unsure
    r = send(client, monkeypatch, f, extra=b"2").json()
    assert r["state"] == "review" and "low_trust:invoice_date" in r["flags"] and books() == 0


def test_a_document_that_is_not_a_tax_invoice_waits_for_a_person(client, monkeypatch):
    r = send(client, monkeypatch, fields(invoice_no="PTEST-6"), doc="proforma").json()
    assert r["state"] == "review" and "not_tax_invoice:proforma" in r["flags"] and books() == 0


def test_confirming_keeps_the_image_reference_and_where_each_field_was_read(client, monkeypatch):
    f = fields(invoice_no="PTEST-3")
    f["invoice_date"]["confidence"] = 0.5
    r = send(client, monkeypatch, f).json()
    got = client.get(f"/api/intake/rows/{r['row_id']}/fields", headers=hdr(client)).json()
    assert "stored only in this company" in got["note"] and next(x for x in got["fields"] if x["name"] == "invoice_date")["review_state"] == "open"
    assert next(x for x in got["fields"] if x["name"] == "total")["bbox"] == [0.1, 0.2, 0.3, 0.05]
    assert client.post(f"/api/intake/rows/{r['row_id']}/decision", json={"decision": "accept", "checked": True}, headers=hdr(client)).status_code == 200
    with connect() as conn:
        bid = conn.execute("select id from book_record where invoice_no = 'PTEST-3'").fetchone()["id"]
    src = client.get(f"/api/books/{bid}/source", headers=hdr(client)).json()
    assert src["decided_by"] == "executive@a.test" and src["image_id"] == got["image_id"]
    assert next(x for x in src["fields"] if x["name"] == "invoice_date")["review_state"] == "confirmed"
    assert next(x for x in src["fields"] if x["name"] == "total")["review_state"] == "trusted"


def test_pictures_are_served_only_to_their_own_company(client, monkeypatch):
    r = send(client, monkeypatch, fields(invoice_no="PTEST-4", total="9"))
    iid = client.get(f"/api/intake/rows/{r.json()['row_id']}/fields", headers=hdr(client)).json()["image_id"]
    ok = client.get(f"/api/intake/images/{iid}", headers=hdr(client))
    assert ok.status_code == 200 and ok.content.startswith(PNG) and ok.headers["content-type"] == "image/png" and "no-store" in ok.headers["cache-control"]
    assert client.get(f"/api/intake/images/{iid}", headers=hdr(client, "executive@b.test")).status_code == 404
    assert client.get(f"/api/intake/images/{iid}").status_code == 401
    assert client.get(f"/api/intake/rows/{r.json()['row_id']}/fields", headers=hdr(client, "executive@b.test")).status_code == 404


def test_bad_pictures_and_repeats_are_refused(client, monkeypatch):
    h = hdr(client)
    assert client.post("/api/intake/photo", json={"name": "a.png", "period": "2026-11", "base64": base64.b64encode(b"%PDF-1.4 not a picture").decode()}, headers=h).status_code == 422
    assert client.post("/api/intake/photo", json={"name": "a.png", "period": "2026-11", "base64": "***"}, headers=h).status_code == 422
    assert send(client, monkeypatch, fields(invoice_no="PTEST-5")).status_code == 200
    assert send(client, monkeypatch, fields(invoice_no="PTEST-5")).status_code == 409


def test_without_an_enabled_vision_slot_the_answer_says_how_to_fix_it(client):
    r = client.post("/api/intake/photo", json={"name": "a.png", "period": "2026-11", "base64": b64(b"no slot")}, headers=hdr(client))
    assert r.status_code == 503 and "CSV or Excel" in r.json()["detail"] and "Settings" in r.json()["detail"]
    with connect() as conn:
        assert conn.execute("select count(*) as n from intake_image where tenant_id = 1").fetchone()["n"] == 0
