import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def headers(client, email):
    token = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {token}"}


def test_reconciled_are_listed_and_a_books_entry_can_be_corrected_and_removed(client):
    ex = headers(client, "executive@a.test")
    mid = client.get("/api/months", headers=ex).json()[0]["id"]

    with connect() as conn:  # another test may have left the month approved, which locks corrections
        conn.execute("update month set status = 'open' where id = %s", (mid,))

    def get(**params):
        return client.get(f"/api/months/{mid}/exceptions", params=params, headers=ex).json()

    done = get(status="reconciled")
    assert len(done["items"]) == done["summary"]["reconciled"] > 0
    # work on a copy of one row, and remove it, so the seeded counts other tests rely on stay put
    with connect() as conn:
        new = conn.execute(
            "insert into book_record select r.* from book_record b, jsonb_populate_record(null::book_record,"
            " to_jsonb(b) || jsonb_build_object('id', nextval('book_record_id_seq'), 'invoice_no', 'BFIX-1', 'row_no', 999999)) r"
            " where b.id = %s returning id", (done["items"][0]["id"],)).fetchone()["id"]
    client.post(f"/api/months/{mid}/match", headers=ex)
    i = next(x for x in get(status="only_in_books")["items"] if x["id"] == new)
    body = {"supplier_gstin": i["gstin"], "invoice_no": "BFIX-2", "taxable": i["taxable"], "igst": i["igst"], "cgst": i["cgst"], "sgst": i["sgst"]}
    assert client.patch(f"/api/books/{new}", json=body, headers=headers(client, "ca@a.test")).status_code == 403
    assert client.patch(f"/api/books/{new}", json=body, headers=headers(client, "executive@b.test")).status_code == 404
    assert client.patch(f"/api/books/{new}", json=body | {"supplier_gstin": "27BAD"}, headers=ex).status_code == 422
    assert client.patch(f"/api/books/{new}", json=body, headers=ex).status_code == 200
    assert next(x for x in get(status="only_in_books")["items"] if x["id"] == new)["invoice_no"] == "BFIX-2"

    assert client.delete(f"/api/books/{new}", headers=ex).status_code == 200
    assert client.delete(f"/api/books/{new}", headers=ex).status_code == 404
    assert get(status="reconciled")["summary"] == done["summary"]
    with connect() as conn:
        assert conn.execute("select before->>'invoice_no' as n from audit_event where action = 'book.remove' and object_id = %s", (str(new),)).fetchone()["n"] == "BFIX-2"
