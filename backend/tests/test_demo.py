"""The ten-minute demo, run through the same endpoints the screens call, on the synthetic tenant with no database edits in between:
one photographed invoice to a signed decision, then one notice to a draft reply marked ready. The model that reads the picture is a stand-in."""
import base64

import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.gstin import make_gstin
from app.intake import vision
from app.law import store
from app.main import app
from app.match.run import run_matching
from app.rules import table

G = make_gstin("29", "DDDDD4444D")
PNG = b"\x89PNG\r\n\x1a\n" + b"demo bill photo"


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
        conn.execute("delete from exhibit")
        conn.execute("delete from explanation where book_id in (select id from book_record where invoice_no like 'DEMO-%')")
        conn.execute("delete from intake_file where name = 'demo-bill.png'")
        conn.execute("delete from book_record where invoice_no like 'DEMO-%'")
        conn.execute("update month set invoice_count = (select count(*) from book_record b where b.tenant_id = month.tenant_id and b.period = month.period) where tenant_id = 1")
        conn.execute("delete from rule")
        table.seed(conn)
        run_matching(conn, 1)


def hdr(client, email):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def test_the_ten_minute_demo_runs_end_to_end_without_manual_fixes(client, monkeypatch):
    ex, ap, ca = hdr(client, "executive@a.test"), hdr(client, "approver@a.test"), hdr(client, "ca@a.test")
    mid = next(m["id"] for m in client.get("/api/months", headers=ex).json() if m["period"] == "2026-11")
    f = dict(supplier_name="Demo Traders", supplier_gstin=G, invoice_no="DEMO-1", invoice_date="05-11-2026", taxable="10000.00", igst="1800.00", cgst="0.00", sgst="0.00", total="11800.00")
    fields = {k: {"value": v, "confidence": 0.95, "page": 1, "bbox": [0.1, 0.2, 0.3, 0.05]} for k, v in f.items()}
    fields["invoice_date"]["confidence"] = 0.5  # the date is blurred on the photo
    monkeypatch.setattr(vision, "read_image", lambda conn, t, media, data: {"fields": vision.clean(fields), "document_type": "tax_invoice", "model_version": "demo-reader"})
    monkeypatch.setattr(store, "search", lambda *a, **k: [])

    # D1 D2: photograph, review beside the picture, confirm
    r = client.post("/api/intake/photo", json={"name": "demo-bill.png", "period": "2026-11", "base64": base64.b64encode(PNG).decode()}, headers=ex).json()
    assert r["state"] == "review" and "low_trust:invoice_date" in r["flags"]
    got = client.get(f"/api/intake/rows/{r['row_id']}/fields", headers=ex).json()
    assert client.get(f"/api/intake/images/{got['image_id']}", headers=ex).content.startswith(PNG)
    assert client.post(f"/api/intake/rows/{r['row_id']}/decision", json={"decision": "accept", "checked": True}, headers=ex).json()["state"] == "accepted"

    # D3: match; the invoice is claimed in the books and not on the portal
    assert client.post(f"/api/months/{mid}/match", headers=ex).status_code == 200
    items = client.get(f"/api/months/{mid}/exceptions", headers=ex).json()["items"]
    assert [i["status"] for i in items if i["invoice_no"] == "DEMO-1"] == ["only_in_books"]

    # D4 D5: explain, then a person signs the decision
    assert client.post(f"/api/months/{mid}/explain", headers=ex).status_code == 200
    mine = [e for e in client.get(f"/api/months/{mid}/explanations", headers=ap).json() if e["invoice_no"] == "DEMO-1"]
    assert len(mine) == 1 and mine[0]["state"] == "pending" and mine[0]["evidence"]
    d = client.post(f"/api/explanations/{mine[0]['id']}/decision", json={"decision": "accept", "note": "demo"}, headers=ap).json()
    assert d["state"] == "accepted"
    signed = [e for e in client.get(f"/api/months/{mid}/explanations", headers=ap).json() if e["invoice_no"] == "DEMO-1"][0]
    assert signed["reviewed_by"] == "approver@a.test" and signed["final_cause"]

    # D6: a notice, read from its text, recomputed across months
    nid = client.post("/api/notices", json={"type": "DRC-01C", "month_id": mid, "head": "total"}, headers=ex).json()["id"]
    text = ("Notice in Form GST DRC-01C dated 05/12/2026. For the month of November 2026 the input tax credit claimed exceeds the credit available "
            "by an excess of Rs. 5,000.00. Please reply on or before 12/12/2026.")
    assert client.post(f"/api/notices/{nid}/text", json={"text": text}, headers=ex).status_code == 200
    rec = client.post(f"/api/notices/{nid}/recompute", headers=ex).json()
    assert any(i["invoice_no"] == "DEMO-1" for i in rec["invoices"]) and rec["deadline"] == "2026-12-12" and rec["months"][-1]["period"] == "2026-11"

    # D7: the evidence pack lists what is missing; a person links a receipt record
    pack = client.get(f"/api/notices/{nid}/evidence", headers=ex).json()
    demo = next(i for i in pack["invoices"] if i["invoice_no"] == "DEMO-1")
    assert "tax_invoice" not in demo["missing"] and "payment" in demo["missing"]
    book_id = demo["book_id"]
    assert client.post("/api/evidence/link", json={"book_id": book_id, "kind": "receipt", "ref": "GRN-DEMO-1"}, headers=ex).status_code == 200

    # D8 D9: the draft reply is checked; a CA marks it ready; nothing is sent
    dr = client.post(f"/api/notices/{nid}/reply", headers=ex).json()
    assert dr["problems"] == [] and "DEMO-1" in dr["body"] and "Nothing is filed" in dr["note"]
    ready = client.post(f"/api/notices/{nid}/reply/{dr['id']}/ready", headers=ca).json()
    assert ready["state"] == "ready" and ready["marked_by"] == "ca@a.test"
