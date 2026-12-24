"""Column mapping accuracy on layouts the synonym list has never seen. The headers are hand-written (invented, in the way different offices name things);
values are synthetic. Compared: known synonyms alone, then words plus value shape."""
from ..gstin import make_gstin
from . import mapping as mp

G = make_gstin("27", "AAAAA0000A")
V = {"supplier_name": "Shree Traders", "supplier_gstin": G, "invoice_no": "INV/25/001", "invoice_date": "05-11-2026", "taxable": "1000.00", "igst": "0.00", "cgst": "90.00", "sgst": "90.00", "total": "1180.00", "ledger": "Freight", "narration": "Freight inward"}
LAYOUTS = [  # field -> header the office used
    {"supplier_name": "Name of Seller", "supplier_gstin": "Seller GST No", "invoice_no": "Bill Ref", "invoice_date": "Bill Dt", "taxable": "Net Amount", "igst": "I-GST", "cgst": "C-GST", "sgst": "S-GST", "total": "Bill Total", "ledger": "Expense Account", "narration": "Notes"},
    {"supplier_name": "Vendor", "supplier_gstin": "Vendor GST Number", "invoice_no": "Document No", "invoice_date": "Posting Date", "taxable": "Amount Before Tax", "igst": "IGST Amt", "cgst": "CGST Amt", "sgst": "SGST Amt", "total": "Total Amount", "ledger": "GL Head", "narration": "Remarks Text"},
    {"supplier_name": "Creditor", "supplier_gstin": "GST Reg No", "invoice_no": "Our Ref No", "invoice_date": "Doc Dt", "taxable": "Basic", "igst": "Integrated Tax Paid", "cgst": "Central Tax Paid", "sgst": "State/UT Tax Paid", "total": "Gross", "ledger": "Account Head", "narration": "Description of Goods"},
    {"supplier_name": "Party", "supplier_gstin": "Party GST", "invoice_no": "Inv Number", "invoice_date": "Inv Dt", "taxable": "Taxable Amt", "igst": "IGST (Rs)", "cgst": "CGST (Rs)", "sgst": "SGST (Rs)", "total": "Invoice Amt", "ledger": "Ledger Head", "narration": "Narr"},
    {"supplier_name": "Firm", "supplier_gstin": "Tax ID", "invoice_no": "Entry Code", "invoice_date": "Day", "taxable": "Pre-tax", "igst": "Tax1", "cgst": "Tax2", "sgst": "Tax3", "total": "Final", "ledger": "Category", "narration": "Extra"},
]


def run() -> dict:
    out = {}
    for name, fn in (("known synonyms only", lambda h, vals: (mp.SYNONYMS.get(mp.squash(h)), "known")), ("words plus value shape", mp.propose)):
        right = total = 0
        by_layout = []
        for lay in LAYOUTS:
            ok = 0
            for field, header in lay.items():
                got = fn(header, [V[field]] * 3)[0]
                ok += got == field
            right += ok
            total += len(lay)
            by_layout.append(round(ok / len(lay), 3))
        out[name] = {"accuracy": round(right / total, 4), "by_layout": by_layout}
    return {"layouts": len(LAYOUTS), "fields": sum(len(l) for l in LAYOUTS), "methods": out,
            "note": "Invented headers and synthetic values. The last layout is deliberately cryptic; a person confirms what is not certain, and the small model is not scored here."}
