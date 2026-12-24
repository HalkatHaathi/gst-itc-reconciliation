"""Creates a fresh test company and loads the GSTR-2B file into it. The app has no 2B upload yet, so this goes straight to the database.

Runs inside the backend container (see README):  python - <label> < load.py
Company "Stress <label>", users executive/approver/ca@<label>.test with the password in DEMO_PASSWORD. A new label gives a clean company.
"""
import json
import sys
from datetime import datetime
from decimal import Decimal

from app.auth import hash_password
from app.db import DEV_PASSWORD, connect

if not DEV_PASSWORD:
    raise SystemExit("Set DEMO_PASSWORD, the password for the test logins")
label = sys.argv[1] if len(sys.argv) > 1 else "run1"
data = json.load(open("/tmp/gstr2b_112026.json"))["data"]
d = lambda s: datetime.strptime(s, "%d-%m-%Y").date()
rows = []
for kind, key, num, dt in (("b2b", "inv", "inum", "dt"), ("cdnr", "nt", "ntnum", "ntdt")):
    for s in data["docdata"].get(kind, []):
        for i in s[key]:
            t = {f: sum(Decimal(str(x[f])) for x in i["items"]) for f in ("txval", "igst", "cgst", "sgst")}
            rows.append((s["ctin"], s["trdnm"], i[num], d(i[dt]), t["txval"], t["igst"], t["cgst"], t["sgst"], d(s["supfildt"]), i["itcavl"], "credit_note" if kind == "cdnr" else "invoice"))
with connect() as conn:
    name = f"Stress {label}"
    conn.execute("insert into tenant (name, gstin) values (%s, %s)", (name, data["gstin"]))
    tid = conn.execute("select id from tenant where name = %s", (name,)).fetchone()["id"]
    for role in ("executive", "approver", "ca"):
        conn.execute("insert into app_user (tenant_id, email, role, password_hash) values (%s,%s,%s,%s)", (tid, f"{role}@{label}.test", role, hash_password(DEV_PASSWORD)))
    conn.execute("insert into month (tenant_id, period, status, invoice_count) values (%s,'2026-11','open',0)", (tid,))
    conn.cursor().executemany(
        "insert into portal_record (tenant_id, period, supplier_gstin, supplier_name, invoice_no, invoice_date, taxable, igst, cgst, sgst, supplier_filing_date, itc_available, doc_type)"
        " values (%s,'2026-11',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", [(tid,) + r for r in rows])
print(f"tenant {name!r} id {tid}: {len(rows)} portal records; log in as executive@{label}.test")
