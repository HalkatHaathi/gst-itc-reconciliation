import base64
import binascii
import hashlib
import io

from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..audit import audit, month_changed
from ..auto import after_change
from ..auth import User, current_user, require
from ..db import connect
from ..slots import llm
from . import photo_eval, vision
from .api import PERIOD, _bill_keys, _in_books, _insert, _open_month, _usable, rematch
from .normalise import normalise

router = APIRouter()
MAX_BYTES = 8_000_000
MAGIC = {b"\xff\xd8\xff": "image/jpeg", b"\x89PNG\r\n\x1a\n": "image/png", b"%PDF-": "application/pdf"}
PDF_PAGES, PDF_CHARS = 5, 20_000
NOTE = "The picture is stored only in this company's own records and is sent only to the vision model this company chose in settings. A scanned PDF has no text in it: take a photo instead."


class Photo(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    period: str = Field(pattern=PERIOD)
    base64: str


def _pdf_text(data: bytes, max_pages: int = PDF_PAGES) -> str:
    from pypdf import PdfReader
    try:
        pages = PdfReader(io.BytesIO(data)).pages
        if len(pages) > max_pages:
            raise HTTPException(422, f"This PDF has more than {max_pages} pages. Upload one document at a time")
        text = "\n".join(p.extract_text() or "" for p in pages)[:PDF_CHARS]
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "This PDF could not be opened. It may be damaged or password-protected")
    if len(text.strip()) < 40:
        raise HTTPException(422, "This PDF is a scan with no text in it. Take a photo of the bill (JPEG or PNG) and upload that")
    return text


@router.post("/api/intake/photo")
def photo(body: Photo, user: User = Depends(require("executive", "approver", "ca"))):
    try:
        data = base64.b64decode(body.base64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, "The file could not be decoded")
    media = next((m for k, m in MAGIC.items() if data.startswith(k)), None)
    if not media or len(data) > MAX_BYTES:
        raise HTTPException(422, "Use a JPEG or PNG photo, or a PDF, under 8 MB")
    text = _pdf_text(data) if media == "application/pdf" else None
    digest = hashlib.sha256(data).hexdigest()
    with connect() as conn:
        if conn.execute("select 1 from intake_image where tenant_id = %s and sha256 = %s", (user.tenant_id, digest)).fetchone():
            raise HTTPException(409, "This bill was already loaded")
        _open_month(conn, user.tenant_id, body.period)  # before the AI call, so a signed-off month costs nothing
        try:
            got = vision.read_text(conn, user.tenant_id, text) if text else vision.read_image(conn, user.tenant_id, media, body.base64)
        except llm.SlotUnavailable:
            raise HTTPException(503, f"Bills cannot be read automatically right now: no AI service is set up, or today's limit is used up. Type the bill into a CSV or Excel file instead, or turn a model on in Settings")
        except Exception as e:  # the provider's own error text has the key scrubbed already
            raise HTTPException(502, f"The AI service could not read this bill. Try again, or load it from a CSV or Excel file. ({str(e)[:200]})")
        fields = got["fields"]
        bad = vision.validate(fields)
        tr = vision.trust(fields, bad)
        row = {f: fields[f]["value"] or "" for f in vision.FIELDS}
        names = {f: f for f in vision.FIELDS}
        rec, flags = normalise(row, names, body.period)
        low = [f for f in vision.FIELDS if tr[f] < vision.REVIEW_BELOW]
        fid = conn.execute("insert into intake_file (tenant_id, name, kind, sha256, period, received_by) values (%s,%s,'image',%s,%s,%s) returning id", (user.tenant_id, body.name, digest, body.period, user.id)).fetchone()["id"]
        iid = conn.execute("insert into intake_image (tenant_id, file_id, media_type, sha256, data) values (%s,%s,%s,%s,%s) returning id", (user.tenant_id, fid, media, digest, data)).fetchone()["id"]
        flags = flags + [f"low_trust:{f}" for f in low]
        if got["document_type"] != "tax_invoice":  # no answer counts as not an invoice: a person looks
            flags.append(f"not_tax_invoice:{got['document_type']}")
        if got["document_type"] == "credit_note":
            rec["doc_type"] = "credit_note"
        if _bill_keys(rec) & _in_books(conn, user.tenant_id):
            flags.append("already_in_books")
        clean = not flags and _usable(rec)
        bid = _insert(conn, user.tenant_id, body.period, rec) if clean else None
        rid = conn.execute("insert into intake_row (file_id, tenant_id, row_no, raw, record, flags, state, book_id) values (%s,%s,1,%s,%s,%s,%s,%s) returning id",
                           (fid, user.tenant_id, Jsonb({"image_id": iid, "model_version": got["model_version"], "document_type": got["document_type"]}), Jsonb(rec), Jsonb(flags), "clean" if clean else "review", bid)).fetchone()["id"]
        for f in vision.FIELDS:
            x = fields[f]
            conn.execute("insert into extracted_field (tenant_id, row_id, image_id, name, value, confidence, trust, page, bbox, validation, review_state) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                         (user.tenant_id, rid, iid, f, x["value"], x["confidence"], tr[f], x["page"], Jsonb(x["bbox"]), Jsonb(bad[f]), "open" if (f in low) else "trusted"))
        month_changed(conn, user, body.period)
        if clean:
            conn.execute("update month set invoice_count = (select count(*) from book_record where tenant_id = %s and period = %s) where tenant_id = %s and period = %s", (user.tenant_id, body.period, user.tenant_id, body.period))
            rematch(conn, user.tenant_id, body.period)
            after_change(conn, user, body.period)
        audit(conn, user, "intake.photo", "intake_file", fid, None, {"name": body.name, "state": "clean" if clean else "review", "flags": flags})
    return {"file_id": fid, "row_id": rid, "state": "clean" if clean else "review", "flags": flags, "model_version": got["model_version"]}


@router.get("/api/intake/rows/{row_id}/fields")
def fields(row_id: int, user: User = Depends(current_user)):
    with connect() as conn:
        rows = conn.execute("select name, value, confidence::float, trust::float, page, bbox, validation, review_state, image_id from extracted_field where tenant_id = %s and row_id = %s order by id", (user.tenant_id, row_id)).fetchall()
    if not rows:
        raise HTTPException(404, "No picture fields for this row")
    return {"image_id": rows[0]["image_id"], "fields": rows, "note": NOTE}


@router.get("/api/intake/images/{image_id}")
def image(image_id: int, user: User = Depends(current_user)):
    with connect() as conn:
        r = conn.execute("select media_type, data from intake_image where id = %s and tenant_id = %s", (image_id, user.tenant_id)).fetchone()
    if not r:
        raise HTTPException(404, "No such picture")
    return Response(bytes(r["data"]), media_type=r["media_type"], headers={"cache-control": "private, no-store"})


@router.get("/api/books/{book_id}/source")
def source(book_id: int, user: User = Depends(current_user)):
    """For the evidence pack: where a book entry that came from a picture was read, with each field's place and who confirmed it."""
    with connect() as conn:
        r = conn.execute("select r.id, r.state, u.email as decided_by from intake_row r left join app_user u on u.id = r.decided_by where r.tenant_id = %s and r.book_id = %s", (user.tenant_id, book_id)).fetchone()
        if not r:
            raise HTTPException(404, "This entry did not come from a picture")
        fs = conn.execute("select name, value, trust::float, page, bbox, review_state, image_id from extracted_field where row_id = %s order by id", (r["id"],)).fetchall()
    return {"row_id": r["id"], "state": r["state"], "decided_by": r["decided_by"], "image_id": fs[0]["image_id"] if fs else None, "fields": fs}


@router.get("/api/intake/photo-eval")
def eval_(user: User = Depends(current_user)):
    return photo_eval.run()
