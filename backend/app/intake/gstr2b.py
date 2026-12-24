"""A GSTR-2B download (JSON or Excel) to portal records. Pure: bytes in, records out.

Built from public descriptions of the file. shortcut: never tried on a real download; check it against the first real one.
Headings are found by their words, not their position, because the Excel layout is not officially described.
"""
import base64
import binascii
import json
import re
from collections import Counter
from decimal import Decimal

from .normalise import parse_date, parse_money
from .read import Unreadable, sheets

GSTIN = re.compile(r"^\d{2}[A-Z0-9]{13}$")
TAXES = ("igst", "cgst", "sgst")
CHANGED = "changes to earlier invoices or notes"  # the first version may already have been claimed in an earlier month, so counting these again could claim twice
NOT_READ = {"b2ba": CHANGED, "cdnra": CHANGED, "cdna": CHANGED, "isd": "credit passed on by a head office", "isda": "credit passed on by a head office", "impg": "imports of goods", "impgsez": "imports from an SEZ", "impga": "changes to imports", "impgseza": "changes to SEZ imports", "ecom": "e-commerce sales", "ecoma": "e-commerce sales"}


def _money(v, where: str) -> Decimal:
    n = parse_money(str(v if v is not None else ""))
    if n is None or not n.is_finite() or abs(n) >= Decimal(10) ** 12:
        raise Unreadable(f"An amount could not be read on {where}")
    return n


def _record(gstin, name, number, when, amounts: dict, itc, filed, kind: str) -> dict:
    g, no = str(gstin or "").strip().upper(), str(number or "").strip()
    if not GSTIN.match(g) or not no:
        raise Unreadable("An entry has no supplier GSTIN or no invoice number")
    d = parse_date(str(when or ""))
    if d is None:
        raise Unreadable(f"The date of invoice {no} could not be read")
    return {"supplier_gstin": g, "supplier_name": str(name or "").strip() or g, "invoice_no": no, "invoice_date": d, "doc_type": kind,
            **{k: _money(v, f"invoice {no}") for k, v in amounts.items()}, "itc_available": "Y" if str(itc or "").strip().upper()[:1] == "Y" else "N",
            "supplier_filing_date": parse_date(str(filed or ""))}


def _kind(code) -> str:
    return "debit_note" if str(code or "").strip().upper().startswith("D") else "credit_note"


def _amounts(doc: dict) -> dict:
    """Amounts sit on the document, or on its items, one per tax rate."""
    lines = [i.get("itm_det", i) for i in (doc.get("items") or doc.get("itms") or [])] or [doc]
    names = {"taxable": ("txval",), "igst": ("igst", "iamt"), "cgst": ("cgst", "camt"), "sgst": ("sgst", "samt")}
    return {k: sum((_money(next((x[a] for a in al if x.get(a) is not None), 0), "an entry") for x in lines), Decimal(0)) for k, al in names.items()}


def _json(text: str) -> tuple[str | None, str | None, list[dict], Counter]:
    try:
        root = json.loads(text)
        while isinstance(root, dict) and "docdata" not in root and isinstance(root.get("data"), dict):
            root = root["data"]
        doc = root["docdata"]
        out, skipped = [], Counter()
        for section in ("b2b", "cdnr", "cdn"):
            for s in doc.get(section) or []:
                note = section.startswith("cdn")
                for d in s.get("nt" if note else "inv") or []:
                    out.append(_record(s.get("ctin"), s.get("trdnm"), d.get("ntnum") or d.get("nt_num") if note else d.get("inum"), d.get("dt") or d.get("ntdt") or d.get("nt_dt"),
                                _amounts(d), d.get("itcavl"), s.get("supfildt"), _kind(d.get("typ") or d.get("ntty")) if note else "invoice"))
        for k, what in NOT_READ.items():
            if doc.get(k):
                skipped[what] += len(doc[k])
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Unreadable("This is not a GSTR-2B file. On the GST portal open GSTR-2B, choose Download, and upload that file here")
    p = str(root.get("rtnprd") or "")
    return root.get("gstin"), (f"{p[2:]}-{p[:2]}" if re.fullmatch(r"(0[1-9]|1[0-2])\d{4}", p) else None), out, skipped


HEADINGS = {  # field -> word patterns on the heading with everything but letters removed; the first that fits a column wins
    "ctin": r"gstinofsupplier|suppliergstin", "trdnm": r"tradelegalname|legalname|tradename", "no": r"(invoice|note|document)number", "date": r"(invoice|note|document)date",
    "type": r"notetype", "taxable": r"taxablevalue", "igst": r"integratedtax", "cgst": r"centraltax", "sgst": r"stateuttax|statetax", "itc": r"itcavailability", "filed": r"filingdate",
}
SHEET = re.compile(r"^(b2b|b2bcdnr|cdnr|b2bdnr)$")


def _columns(rows: list[list]) -> tuple[dict, int] | None:
    """The heading may be split over several rows, so everything above the first line that starts with a GSTIN is read as heading."""
    first = next((i for i, r in enumerate(rows) if any(GSTIN.match(str(c).strip().upper()) for c in r[:3])), None)
    if first is None:
        return None
    cols: dict = {}
    for i in range(max((len(r) for r in rows[:first]), default=0)):
        for r in rows[:first]:
            h = re.sub(r"[^a-z]", "", str(r[i]).lower()) if i < len(r) else ""
            f = next((f for f, pat in HEADINGS.items() if re.search(pat, h)), None) if len(h) < 60 else None
            if f:
                cols.setdefault(f, i)
    return cols, first


def _excel(data: bytes) -> tuple[None, None, list[dict], Counter]:
    out, found, skipped = [], False, Counter()
    for name, rows in sheets(data).items():
        key = re.sub(r"[^a-z0-9]", "", name.lower())
        if not SHEET.match(key):
            what = NOT_READ.get(key.removeprefix("b2b") if key.startswith("b2bcdnr") else key)
            n = sum(any(GSTIN.match(str(c).strip().upper()) for c in r[:3]) for r in rows) if what else 0
            if n:
                skipped[what] += n
            continue
        found = True
        got = _columns(rows)
        if got is None:
            continue
        cols, first = got
        missing = [f for f in ("ctin", "no", "date", "taxable", "igst", "cgst", "sgst", "itc") if f not in cols]
        if missing:
            raise Unreadable(f"The sheet {name} is missing expected columns. Try the JSON download instead")
        by: dict = {}
        for r in rows[first:]:
            cell = lambda f: r[cols[f]] if f in cols and cols[f] < len(r) else ""
            if not GSTIN.match(str(cell("ctin")).strip().upper()):
                continue  # totals and blank lines
            kind = ("debit_note" if "dnr" in key and "cdnr" not in key else _kind(cell("type"))) if "dnr" in key else "invoice"
            rec = _record(cell("ctin"), cell("trdnm"), cell("no"), cell("date"), {k: cell(k) for k in ("taxable", *TAXES)}, cell("itc"), cell("filed"), kind)
            old = by.setdefault((rec["supplier_gstin"], rec["invoice_no"], kind), rec)
            if old is not rec:  # one line per tax rate: add them up
                for k in ("taxable", *TAXES):
                    old[k] += rec[k]
        out += by.values()
    if not found:
        raise Unreadable("No B2B sheet was found. On the GST portal open GSTR-2B, choose Download, and upload that file here")
    return None, None, out, skipped


def parse(name: str, text: str | None, b64: str | None) -> dict:
    """Returns {gstin, period, records, skipped}. gstin and period are None when the file does not say."""
    if name.lower().endswith(".xlsx"):
        try:
            gstin, period, got, skipped = _excel(base64.b64decode(b64 or "", validate=True))
        except (binascii.Error, ValueError):
            raise Unreadable("The file could not be read")
    elif name.lower().endswith(".json"):
        gstin, period, got, skipped = _json(text or "")
    else:
        raise Unreadable("Use the JSON or Excel (.xlsx) file downloaded from the GST portal")
    one = {(r["supplier_gstin"], r["invoice_no"], r["doc_type"]): r for r in got}
    return {"gstin": gstin, "period": period, "records": list(one.values()), "skipped": dict(skipped)}
