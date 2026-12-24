"""Tally's own XML export (Day Book or Purchase Register, "XML (Data Interchange)") to the same rows a spreadsheet gives.

Tally writes a purchase as a voucher with ledger lines: the supplier on one side, the purchase, tax and round-off ledgers on the other.
Not yet tried on a file from a real Tally: the names of the tags come from Tally's published format and common exports.
"""
import re
import xml.etree.ElementTree as ET
from decimal import Decimal

from .normalise import parse_money
from .read import MAX_ROWS, Unreadable

HEADS = ["Supplier name", "GSTIN", "Invoice no", "Invoice date", "Taxable value", "IGST", "CGST", "SGST", "Total", "Ledger", "Narration", "Voucher type"]
TAX = (("CGST", r"cgst|central tax"), ("SGST", r"sgst|utgst|state tax"), ("IGST", r"igst|integrated tax"))
APART = re.compile(r"(?i)round|\btds\b|\btcs\b|\bcess\b")  # neither the price nor a tax we compare; if it matters the total will not add up and a person looks


def _text(data: bytes) -> str:
    """Tally saves UTF-16 or UTF-8, and leaves in control characters that XML does not allow."""
    try:
        t = data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError:
        t = data.decode("cp1252", "replace")
    if re.search(r"<!(DOCTYPE|ENTITY)", t, re.I):
        raise Unreadable("This is not a Tally export")
    t = re.sub(r"&#(x[0-9a-fA-F]+|\d+);", lambda m: m.group() if (int(m[1][1:], 16) if m[1][0] == "x" else int(m[1])) >= 32 else "", t)
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]|^\s*<\?xml[^>]*\?>|xmlns:\w+=\"[^\"]*\"", "", t).replace("UDF:", "UDF_")


def _day(s: str) -> str:
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if re.fullmatch(r"\d{8}", s) else s


def _lines(v) -> list[tuple[str, Decimal]]:
    out = []
    for path in ("ALLLEDGERENTRIES.LIST", "LEDGERENTRIES.LIST", "ALLINVENTORYENTRIES.LIST/ACCOUNTINGALLOCATIONS.LIST", "INVENTORYENTRIES.LIST/ACCOUNTINGALLOCATIONS.LIST"):
        for e in v.findall(path):
            name, amount = (e.findtext("LEDGERNAME") or "").strip(), parse_money(e.findtext("AMOUNT") or "")
            if amount is None:
                raise Unreadable(f"An amount in voucher {v.findtext('VOUCHERNUMBER') or '?'} could not be read")
            if name:
                out.append((name, amount))
    return out


def rows(data: bytes) -> tuple[list[str], list[dict]]:
    try:
        root = ET.fromstring(_text(data))
    except ET.ParseError:
        raise Unreadable("This XML file could not be read. In Tally open the Purchase Register, press Export, and choose XML or Excel")
    out = []
    for v in root.iter("VOUCHER"):
        get = lambda k: (v.findtext(k) or "").strip()  # noqa: E731
        kind = get("VOUCHERTYPENAME") or v.get("VCHTYPE", "")
        if not re.search(r"purchase|debit note", kind, re.I) or re.search(r"order", kind, re.I) or "Yes" in (get("ISCANCELLED"), get("ISOPTIONAL")):
            continue
        party, sums, price, ledgers = get("PARTYLEDGERNAME") or get("PARTYNAME"), {"CGST": Decimal(0), "SGST": Decimal(0), "IGST": Decimal(0)}, Decimal(0), {}
        total = None
        for name, amount in _lines(v):
            tax = next((k for k, pat in TAX if re.search(pat, name, re.I)), None)
            if name == party:
                total = (total or Decimal(0)) + amount
            elif tax:
                sums[tax] += amount
            elif not APART.search(name):
                price += amount
                ledgers[name] = ledgers.get(name, Decimal(0)) + abs(amount)
        amounts = {"Taxable value": price, **sums, "Total": total}
        out.append({"Supplier name": get("PARTYNAME") or party, "GSTIN": get("PARTYGSTIN"), "Invoice no": get("REFERENCE"), "Invoice date": _day(get("REFERENCEDATE") or get("DATE")),
                    **{k: "" if a is None else str(abs(a)) for k, a in amounts.items()}, "Ledger": max(ledgers, key=ledgers.get, default=""), "Narration": get("NARRATION"), "Voucher type": kind})
        if len(out) > MAX_ROWS:
            raise Unreadable("Too many rows")
    if not out:
        raise Unreadable("No purchase or debit note vouchers were found in this file. In Tally open the Purchase Register or Day Book for the month and export that")
    return HEADS, out
