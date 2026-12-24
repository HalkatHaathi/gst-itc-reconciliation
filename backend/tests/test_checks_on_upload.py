"""Undo of a pair decision, the checks that run by themselves, notice PDF upload and the retrieval checks."""
import base64

from app.db import connect
from app.law import checker
from app.slots import llm

from test_review import client, headers, queue, restore_state, summary  # noqa: F401  (shared fixtures)


def test_relevance_and_model_doubts(monkeypatch):
    assert checker.relevant({"text": "Credit on motor vehicles is blocked.", "section_ref": None}, ("motor",))
    assert not checker.relevant({"text": "Returns are filed monthly.", "section_ref": "39"}, ("motor", "car"))
    said = '{"unsupported": ["The limit is 500 days.", "Not in the draft."]}'
    monkeypatch.setattr(llm, "complete", lambda *a, **k: {"text": said})
    assert checker.unsupported(None, 1, "Hello. The limit is 500 days.", ["x"]) == ["The limit is 500 days."]

    def off(*a, **k):
        raise llm.SlotUnavailable("off")
    monkeypatch.setattr(llm, "complete", off)
    assert checker.unsupported(None, 1, "The limit is 500 days.", []) == []


def _pdf(line: str) -> str:
    stream = f"BT /F1 10 Tf 20 700 Td ({line}) Tj ET".encode()
    objs = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>", b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
            b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream), b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, at = b"%PDF-1.4\n", []
    for n, o in enumerate(objs, 1):
        at.append(len(out))
        out += b"%d 0 obj%sendobj\n" % (n, o)
    xref = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % a for a in at) + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % xref
    return base64.b64encode(out).decode()


def test_undo_brings_a_decided_pair_back(client):  # noqa: F811
    h = headers(client, "executive@a.test")
    mid, q = queue(client, h)
    before, first = summary(client, h, mid), q["items"][0]
    url = f"/api/proposals/{first['id']}"
    assert client.post(f"{url}/undo", headers=h).status_code == 409
    for decision in ("confirm", "reject"):
        assert client.post(f"{url}/decision", json={"decision": decision}, headers=h).status_code == 200
        assert client.post(f"{url}/undo", headers=h).status_code == 200
        assert summary(client, h, mid) == before
        assert queue(client, h)[1]["counts"] == q["counts"]
    why = client.get(f"/api/months/{mid}/explanations", headers=h).json()
    assert why and all(w["label"] for w in why)  # explained without anyone pressing a button


def test_a_notice_pdf_is_recorded_once(client):  # noqa: F811
    h = headers(client, "executive@a.test")
    body = {"name": "n.pdf", "base64": _pdf("FORM GST DRC-01C for the month of November 2026. Excess amount of Rs. 1234.00 reply on or before 05/01/2027")}
    try:
        r = client.post("/api/notices/from-pdf", json=body, headers=h)
        assert r.status_code == 200, r.text
        n = client.get(f"/api/notices/{r.json()['id']}", headers=h).json()
        assert (n["type"], n["period"], n["stated_excess"], str(n["deadline"]), n["recomputed"]) == ("DRC-01C", "2026-11", "1234.00", "2027-01-05", True)
        assert client.post("/api/notices/from-pdf", json=body, headers=h).status_code == 409
        assert client.post("/api/notices/from-pdf", json={"name": "x.pdf", "base64": _pdf("A letter that says nothing about which notice or month this is")}, headers=h).status_code == 422
    finally:
        with connect() as conn:
            conn.execute("delete from notice")
