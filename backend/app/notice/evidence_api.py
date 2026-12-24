from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from ..audit import audit
from ..auth import User, current_user, require
from ..db import connect
from . import evidence
from .api import WHO, _get

router = APIRouter()
NOTE = "Lists what exists and what is missing. It does not say the evidence is enough; a CA decides that. A lead is a suggestion until a person links it."


def _pack(conn, user: User, nid: int):
    n = _get(conn, user, nid)
    if n["recomputed_at"] is None:
        raise HTTPException(409, "Recompute the notice first; the pack is built for the invoices that explain the excess")
    return n, evidence.assemble(conn, user.tenant_id, n["invoices"])


@router.get("/api/notices/{nid}/evidence")
def get(nid: int, user: User = Depends(current_user)):
    with connect() as conn:
        _, pack = _pack(conn, user, nid)
    return {**pack, "note": NOTE}


class Link(BaseModel):
    book_id: int
    kind: str = Field(pattern="^(tax_invoice|payment|delivery|receipt)$")
    ref: str = Field(min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=300)


@router.post("/api/evidence/link")
def link(body: Link, user: User = Depends(require(*WHO))):
    """A person links an exhibit to an invoice: a lead from the pack (bank_line:ID or eway:NUMBER) or a document reference they name."""
    with connect() as conn:
        b = conn.execute("select invoice_no, supplier_gstin from book_record where id = %s and tenant_id = %s", (body.book_id, user.tenant_id)).fetchone()
        if not b:
            raise HTTPException(404, "No such invoice")
        if body.ref.startswith("bank_line:"):
            ok = body.ref[10:].isdigit() and conn.execute("select 1 from bank_line where id = %s and tenant_id = %s", (int(body.ref[10:]), user.tenant_id)).fetchone()
            if body.kind != "payment" or not ok:
                raise HTTPException(422, "That bank line does not exist or the kind is not payment")
        if body.ref.startswith("eway:"):
            ok = conn.execute("select 1 from eway_bill where tenant_id = %s and supplier_gstin = %s and number = %s", (user.tenant_id, b["supplier_gstin"], body.ref[5:])).fetchone()
            if body.kind != "delivery" or not ok:
                raise HTTPException(422, "No such e-way bill for this supplier, or the kind is not delivery")
        x = conn.execute("insert into exhibit (tenant_id, book_id, kind, ref, note, linked_by) values (%s,%s,%s,%s,%s,%s) on conflict do nothing returning id",
                         (user.tenant_id, body.book_id, body.kind, body.ref, body.note, user.email)).fetchone()
        if not x:
            raise HTTPException(409, "Already linked")
        audit(conn, user, "evidence.link", "exhibit", x["id"], None, body.model_dump())
    return {"id": x["id"], "state": "Verified", "linked_by": user.email}


@router.get("/api/notices/{nid}/evidence.zip")
def export(nid: int, user: User = Depends(current_user)):
    with connect() as conn:
        n, pack = _pack(conn, user, nid)
        ids = {x["image_id"] for i in pack["invoices"] for x in i["exhibits"] if x.get("image_id")}
        images = {r["id"]: ({"image/png": "png"}.get(r["media_type"], "jpg"), bytes(r["data"])) for r in conn.execute("select id, media_type, data from intake_image where tenant_id = %s and id = any(%s)", (user.tenant_id, list(ids))).fetchall()}
        audit(conn, user, "evidence.export", "notice", nid, None, {"invoices": len(pack["invoices"]), "gaps": len(pack["gaps"])})
    return Response(evidence.to_zip(n, pack, images), media_type="application/zip", headers={"content-disposition": f'attachment; filename="evidence-{n["period"]}-{n["id"]}.zip"'})
