"""Header to standard field. Order: the company's saved mapping, known synonyms, word rules plus the look of the values, then (headers only) a small model.
Anything but the first two is a proposal that a person confirms."""
import json
import re

FIELDS = ("supplier_name", "supplier_gstin", "invoice_no", "invoice_date", "taxable", "igst", "cgst", "sgst", "total", "ledger", "narration", "doc_type")
ADDED = ("taxable", "igst", "cgst", "sgst")  # accounting packages give each rate its own column; these are summed
IGNORE = "ignore"  # saved when a person says a column is not needed, so it is never guessed at again
REQUIRED = ("supplier_gstin", "invoice_no", "invoice_date", "taxable")

SYNONYMS = {
    "suppliername": "supplier_name", "partyname": "supplier_name", "vendorname": "supplier_name", "particulars": "supplier_name", "supplier": "supplier_name",
    "suppliergstin": "supplier_gstin", "gstin": "supplier_gstin", "gstinuin": "supplier_gstin", "partygstin": "supplier_gstin", "vendorgstin": "supplier_gstin",
    "invoiceno": "invoice_no", "invoicenumber": "invoice_no", "billno": "invoice_no", "billnumber": "invoice_no", "voucherno": "invoice_no", "supplierinvoiceno": "invoice_no", "invno": "invoice_no",
    "invoicedate": "invoice_date", "date": "invoice_date", "billdate": "invoice_date", "supplierinvoicedate": "invoice_date", "invdate": "invoice_date",
    "taxable": "taxable", "taxablevalue": "taxable", "basicvalue": "taxable", "value": "taxable", "assessablevalue": "taxable",
    "igst": "igst", "integratedtax": "igst", "inputigst": "igst", "cgst": "cgst", "centraltax": "cgst", "inputcgst": "cgst", "sgst": "sgst", "statetax": "sgst", "inputsgst": "sgst",
    "total": "total", "invoicevalue": "total", "grosstotal": "total", "grandtotal": "total", "billamount": "total",
    "ledger": "ledger", "ledgername": "ledger", "expensehead": "ledger", "narration": "narration", "remarks": "narration", "description": "narration",
    "vouchertype": "doc_type", "vchtype": "doc_type", "documenttype": "doc_type", "doctype": "doc_type", "notetype": "doc_type", "invoicetype": "doc_type", "billtype": "doc_type",
}
BEST = {"supplierinvoiceno": "invoice_no", "supplierinvoicedate": "invoice_date"}  # Tally also gives its own voucher number and date; the supplier's are the ones the portal knows
WORDS = [  # (pattern on the squashed header, field); first match wins, so the specific ones come first
    (r"cgst|central", "cgst"), (r"sgst|utgst|statetax|statetax", "sgst"), (r"igst|integrated", "igst"),
    (r"gstin|gstno|gstnumber|gstin", "supplier_gstin"),
    (r"taxable|basic|assessable|netamount|beforetax", "taxable"), (r"grand|gross|invoicevalue|billamount|totalamount|^total", "total"),
    (r"inv.*no|bill.*no|(inv|bill).*num|voucher|docno|refno", "invoice_no"), (r"date|dt$", "invoice_date"),
    (r"party|vendor|supplier|seller|particulars|name", "supplier_name"), (r"ledger|account|expense|head", "ledger"), (r"narr|remark|descr|note|details|item", "narration"),
]
GSTIN_SHAPE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]$")
DATE_SHAPE = re.compile(r"^\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}$|^\d{1,2}[-/ ][A-Za-z]{3}[-/ ]\d{2,4}$")


def squash(h: str) -> str:
    return re.sub(r"[^a-z0-9]", "", h.lower())


def sniff(values: list[str]) -> str | None:
    vals = [v for v in values if v][:50]
    if len(vals) < 2:
        return None
    if sum(bool(GSTIN_SHAPE.match(v.upper())) for v in vals) >= .7 * len(vals):
        return "supplier_gstin"
    if sum(bool(DATE_SHAPE.match(v)) for v in vals) >= .7 * len(vals):
        return "invoice_date"
    return None


def propose(header: str, values: list[str]) -> tuple[str | None, str]:
    """No saved mapping and no model: (field, how)."""
    k = squash(header)
    if k in SYNONYMS:
        return SYNONYMS[k], "known"
    for pat, field in WORDS:
        if re.search(pat, k):
            return field, "words"
    f = sniff(values)
    return (f, "values") if f else (None, "none")


def ask_model(conn, tenant_id: int, headers: list[str]) -> dict:
    """Headers only: no row values leave the company. Returns {header: field}; empty when the small slot is not usable."""
    from ..slots import llm
    msg = ("Map each spreadsheet column header to one of these fields, or null: " + ", ".join(FIELDS) + ". Answer with a JSON object of header to field and nothing else.\nHeaders: " + json.dumps(headers))
    try:
        out = llm.complete(conn, tenant_id, "small", [{"role": "user", "content": msg}], "column_mapping", 400)
        raw = json.loads(re.search(r"\{.*\}", out["text"], re.S).group())
    except Exception:
        return {}
    return {h: f for h, f in raw.items() if h in headers and f in FIELDS}


def _another_rate(header: str, field: str) -> bool:
    """'Input CGST 9%' beside 'Input CGST 14%' is more of the same tax. A column that only gives the rate, such as 'CGST %' or 'CGST rate', is not an amount."""
    h = header.lower().replace(" ", "")
    return field != "taxable" and "rate" not in h and not (h.endswith("%") and not re.search(r"\d%$", h))


def fields(cols: list[dict]) -> dict:
    """field -> the headers that feed it; more than one only for amounts that are added up."""
    out: dict = {}
    for c in cols:
        if c["field"]:
            out.setdefault(c["field"], []).append(c["header"])
    return out


def resolve(conn, tenant_id: int, headers: list[str], rows: list[dict], use_model: bool = True) -> list[dict]:
    saved = {r["header"]: r["field"] for r in conn.execute("select header, field from column_map where tenant_id = %s", (tenant_id,)).fetchall()}
    out, taken = [], set()
    best = {f for h, f in BEST.items() if h in {squash(x) for x in headers} and saved.get(h, f) == f}
    for h in headers:
        if squash(h) not in BEST and SYNONYMS.get(squash(h)) in best and saved.get(squash(h), IGNORE) in (IGNORE, SYNONYMS[squash(h)]):
            out.append({"header": h, "field": None, "how": "ignored"})
        elif squash(h) in saved:
            f = saved[squash(h)]
            out.append({"header": h, "field": None, "how": "ignored"} if f == IGNORE else {"header": h, "field": f, "how": "saved"})
        else:
            f, how = propose(h, [r.get(h, "") for r in rows])
            out.append({"header": h, "field": f, "how": how})
    for o in out:  # two columns may not feed one field: the later one is dropped to a proposal for a person
        if o["field"] in taken and o["field"] in ADDED and (o["how"] == "saved" or _another_rate(o["header"], o["field"])):
            continue
        if o["field"] in taken:
            o["field"], o["how"] = None, "duplicate"
        elif o["field"]:
            taken.add(o["field"])
    for o in out:  # "Date" was not needed in one file, but in this one it is the only date: ask again
        f = SYNONYMS.get(squash(o["header"]))
        if o["how"] == "ignored" and f in REQUIRED and f not in taken:
            o["field"], o["how"] = f, "words"
            taken.add(f)
    left = [o for o in out if o["field"] is None and o["how"] != "ignored"]
    if use_model and left:
        got = ask_model(conn, tenant_id, [o["header"] for o in left])
        for o in left:
            f = got.get(o["header"])
            if f and f not in taken:
                o["field"], o["how"] = f, "model"
                taken.add(f)
    return out
