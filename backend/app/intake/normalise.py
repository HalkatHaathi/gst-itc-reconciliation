"""Row text to a normalised record, with the checks that decide whether a person must look. Pure."""
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from ..gstin import valid

DATE_FORMATS = ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%b-%y", "%d-%b-%Y", "%d.%m.%Y", "%d %b %Y", "%d/%m/%y", "%d-%m-%y")
MONEY = ("taxable", "igst", "cgst", "sgst", "total")
LARGEST = Decimal(10) ** 12  # what a books entry can hold
WINDOW_MONTHS = 24  # a project heuristic, not law: older than this is probably a typing error


def parse_date(s: str) -> date | None:
    s = (s or "").strip()
    if re.fullmatch(r"\d{5}(\.\d+)?", s):  # an Excel serial number
        return date(1899, 12, 30) + timedelta(days=int(float(s)))
    for f in DATE_FORMATS:
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def parse_money(s: str) -> Decimal | None:
    t = (s or "").strip().replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").strip()
    if t == "":
        return Decimal(0)
    neg = t.startswith("(") and t.endswith(")") or t.upper().endswith("CR")
    t = re.sub(r"(?i)^\(|\)$|dr$|cr$", "", t).strip()
    try:
        v = Decimal(t)
    except InvalidOperation:
        return None
    if not v.is_finite():
        return None
    return -v if neg else v


def doc_type(said: str, amounts: list) -> str:
    """What the entry does to the credit. In the buyer's books a purchase return is a "debit note", while the supplier reports the same thing as a
    credit note, so both words mean less credit here; so does an entry whose amounts are all negative. "debit_note", our own word, is chosen by a person
    for a supplier's extra charge."""
    t = (said or "").strip().lower()
    if t in ("invoice", "credit_note", "debit_note"):
        return t
    if re.search(r"credit|debit|return|^(cn|dn|cdn|c|d)$", t) or (any(a for a in amounts) and all(a is not None and a <= 0 for a in amounts)):
        return "credit_note"
    return "invoice"


def _added(row: dict, heads) -> Decimal | None:
    parts = [parse_money(row.get(h, "")) for h in ([heads] if isinstance(heads, str) else heads)]
    return None if None in parts else sum(parts)


def month_index(d: date) -> int:
    return d.year * 12 + d.month - 1


def normalise(row: dict, mapping: dict, period: str) -> tuple[dict, list[str]]:
    """mapping: field -> header, or a list of headers to add up. Returns (record, flags). The record holds the parsed values, or None where unreadable."""
    get = lambda f: (row.get(mapping[f] if isinstance(mapping[f], str) else mapping[f][0], "") if f in mapping else "")
    rec, flags = {}, []
    rec["supplier_name"], rec["ledger"], rec["narration"] = get("supplier_name"), get("ledger"), get("narration")
    g = re.sub(r"\s", "", get("supplier_gstin")).upper()
    rec["supplier_gstin"] = g
    if not g:
        flags.append("gstin_missing")
    elif not valid(g):
        flags.append("gstin_invalid")
    rec["invoice_no"] = get("invoice_no")
    if not rec["invoice_no"]:
        flags.append("invoice_no_missing")
    d = parse_date(get("invoice_date"))
    rec["invoice_date"] = d.isoformat() if d else None
    if d is None:
        flags.append("date_unreadable")
    else:
        y, m = int(period[:4]), int(period[5:7])
        if month_index(d) > y * 12 + m - 1 or month_index(d) < y * 12 + m - 1 - WINDOW_MONTHS:
            flags.append("date_outside_window")
    read = {f: _added(row, mapping[f]) if f in mapping else (None if f == "total" else Decimal(0)) for f in MONEY}
    rec["doc_type"] = doc_type(get("doc_type"), [read[f] for f in MONEY if f in mapping])
    for f in MONEY:
        v = read[f]
        if rec["doc_type"] == "credit_note" and v is not None:
            v = abs(v)  # kept as a positive amount with its type, the way the portal keeps it
        rec[f] = None if v is None and f in mapping else v
        if f in mapping and v is None:
            flags.append(f"{f}_unreadable")
        elif v is not None and v < 0:
            flags.append(f"{f}_negative")
        elif v is not None and v >= LARGEST:
            flags.append(f"{f}_too_large")
    parts = [rec[f] for f in ("taxable", "igst", "cgst", "sgst")]
    if "total" in mapping and rec["total"] is not None and all(p is not None for p in parts):
        if abs(sum(parts) - rec["total"]) > 1:
            flags.append("total_mismatch")
    elif "total" not in mapping and all(p is not None for p in parts):
        rec["total"] = sum(parts)
    return {k: (str(v) if isinstance(v, Decimal) else v) for k, v in rec.items()}, flags
