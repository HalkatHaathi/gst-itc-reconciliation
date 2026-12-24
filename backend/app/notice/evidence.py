"""The evidence pack: for each invoice that explains an excess, which exhibits exist, where each came from, and which are missing.
An exhibit is Verified only when the system matched it exactly or a person linked it. Anything found by a looser join is an Unverified lead."""
import csv
import io
import re
import zipfile

KINDS = ("tax_invoice", "gstr2b_row", "payment", "delivery", "receipt", "supplier_status")
LABEL = {"tax_invoice": "Tax invoice", "gstr2b_row": "GSTR-2B row", "payment": "Payment", "delivery": "E-way bill or delivery proof", "receipt": "Receipt record", "supplier_status": "Supplier status"}
VERIFIED, LEAD = "Verified", "Unverified lead"


def _key(s: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def _ex(kind, source, state, ref, **extra):
    return {"kind": kind, "source": source, "state": state, "ref": ref, **extra}


def for_invoice(conn, tenant_id: int, book_id: int, invoice_no: str, gstin: str) -> list[dict]:
    out = []
    img = conn.execute("select i.id from intake_row r join intake_image i on i.id = (r.raw->>'image_id')::int where r.book_id = %s and r.tenant_id = %s limit 1", (book_id, tenant_id)).fetchone()
    if img:
        out.append(_ex("tax_invoice", "photo of the bill loaded at intake", VERIFIED, f"image:{img['id']}", image_id=img["id"]))
    m = conn.execute("select p.id, p.period, p.itc_available from match_status s join portal_record p on p.id = s.partner_id where s.side = 'book' and s.record_id = %s and not s.duplicate", (book_id,)).fetchone()
    if m:
        out.append(_ex("gstr2b_row", f"portal copy, {m['period']}, exact match", VERIFIED, f"portal:{m['id']}", credit_available=m["itc_available"]))
    for p in conn.execute("select id, source, paid_on, amount from payment where book_id = %s and tenant_id = %s order by id", (book_id, tenant_id)).fetchall():
        out.append(_ex("payment", {"bank_line": "bank line linked by a person", "ledger": "the company's ledger entry", "synthetic": "made-up test payment"}[p["source"]],
                       VERIFIED if p["source"] == "bank_line" else LEAD, f"payment:{p['id']}", paid_on=p["paid_on"].isoformat(), amount=str(p["amount"])))
    for b in conn.execute("select id, line_date, amount from bank_line where tenant_id = %s and suggested_book_id = %s and state <> 'Linked'", (tenant_id, book_id)).fetchall():
        out.append(_ex("payment", "bank line suggested by matching, not yet linked", LEAD, f"bank_line:{b['id']}", paid_on=b["line_date"].isoformat(), amount=str(b["amount"])))
    for e in conn.execute("select number, invoice_no from eway_bill where tenant_id = %s and supplier_gstin = %s", (tenant_id, gstin)).fetchall():
        if e["invoice_no"] == invoice_no:
            out.append(_ex("delivery", "e-way bill register, exact invoice number", VERIFIED, f"eway:{e['number']}"))
        elif _key(e["invoice_no"]) == _key(invoice_no):
            out.append(_ex("delivery", f"e-way bill register, invoice number written differently ({e['invoice_no']})", LEAD, f"eway:{e['number']}"))
    for x in conn.execute("select kind, ref, note, state, linked_by from exhibit where tenant_id = %s and book_id = %s order by id", (tenant_id, book_id)).fetchall():
        out.append(_ex(x["kind"], f"linked by {x['linked_by']}", x["state"], x["ref"], note=x["note"]))
    s = conn.execute("select status, status_state, status_source from supplier where tenant_id = %s and gstin = %s", (tenant_id, gstin)).fetchone()
    if s and s["status_state"] == VERIFIED:
        out.append(_ex("supplier_status", s["status_source"] or "recorded", VERIFIED, f"status:{s['status']}"))
    # a lead already linked by a person is shown once, as the linked exhibit
    linked = {(x["kind"], x["ref"]) for x in out if x["state"] == VERIFIED}
    return [x for x in out if not (x["state"] == LEAD and (x["kind"], x["ref"]) in linked)]


def assemble(conn, tenant_id: int, invoices: list[dict]) -> dict:
    pack, gaps = [], []
    for inv in invoices:
        ex = for_invoice(conn, tenant_id, inv["book_id"], inv["invoice_no"], inv["gstin"])
        need = {}
        for k in KINDS:
            have = [x for x in ex if x["kind"] == k]
            if not any(x["state"] == VERIFIED for x in have):
                need[k] = "only an Unverified lead exists" if have else "nothing found"
        gaps += [{"book_id": inv["book_id"], "invoice_no": inv["invoice_no"], "kind": k, "label": LABEL[k], "why": w} for k, w in need.items()]
        pack.append({"book_id": inv["book_id"], "invoice_no": inv["invoice_no"], "gstin": inv["gstin"], "excess": inv["excess"], "belongs_to": inv["belongs_to"], "exhibits": ex, "missing": list(need)})
    return {"invoices": pack, "gaps": gaps}


def to_zip(notice: dict, pack: dict, images: dict) -> bytes:
    """An indexed folder: INDEX.csv, GAPS.csv, and one folder per invoice with a summary and the bill photo where there is one."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        idx = io.StringIO()
        w = csv.writer(idx, lineterminator="\n")
        w.writerow(["invoice", "exhibit", "state", "source", "reference"])
        for n, inv in enumerate(pack["invoices"], 1):
            for x in inv["exhibits"]:
                w.writerow([inv["invoice_no"], LABEL[x["kind"]], x["state"], x["source"], x["ref"]])
            for k in inv["missing"]:
                w.writerow([inv["invoice_no"], LABEL[k], "MISSING", "", ""])
            folder = f"{n:03d}-{_key(inv['invoice_no'])}"
            lines = [f"Invoice {inv['invoice_no']}  supplier {inv['gstin']}  excess {inv['excess']}  belongs to {inv['belongs_to']}", ""]
            lines += [f"{LABEL[x['kind']]}: {x['state']} - {x['source']} ({x['ref']})" for x in inv["exhibits"]] + [f"MISSING: {LABEL[k]}" for k in inv["missing"]]
            z.writestr(f"{folder}/summary.txt", "\n".join(lines) + "\n")
            for x in inv["exhibits"]:
                if x.get("image_id") in images:
                    z.writestr(f"{folder}/bill.{images[x['image_id']][0]}", images[x["image_id"]][1])
        z.writestr("INDEX.csv", idx.getvalue())
        g = io.StringIO()
        w = csv.writer(g, lineterminator="\n")
        w.writerow(["invoice", "missing", "why"])
        for x in pack["gaps"]:
            w.writerow([x["invoice_no"], x["label"], x["why"]])
        z.writestr("GAPS.csv", g.getvalue())
        z.writestr("README.txt", f"Evidence pack for {notice['type']} {notice['period']} ({notice['head']}).\nAn exhibit marked Verified was matched exactly or linked by a person. An Unverified lead is a suggestion only.\nThis pack lists what exists and what is missing; it does not say the evidence is sufficient. Nothing is filed or sent.\n")
    return buf.getvalue()
