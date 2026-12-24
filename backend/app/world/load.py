"""Loads generated files into the database, reading them the way a client export would be read."""
import csv
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from psycopg.types.json import Jsonb

from .generate import PERIOD, build, write_files


def _date(s):
    return datetime.strptime(s, "%d-%m-%Y").date()


def load_files(conn, tenant_id: int, directory) -> None:
    d = Path(directory)
    cur = conn.cursor()
    with open(d / "purchase_register.csv", newline="") as f:
        cur.executemany(
            "insert into book_record (tenant_id, period, row_no, supplier_name, supplier_gstin, invoice_no, invoice_date,"
            " taxable, igst, cgst, sgst, total, ledger) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            [(tenant_id, PERIOD, int(r["row"]), r["supplier_name"], r["supplier_gstin"], r["invoice_no"], _date(r["invoice_date"]),
              Decimal(r["taxable"]), Decimal(r["igst"]), Decimal(r["cgst"]), Decimal(r["sgst"]), Decimal(r["total"]), r["ledger"])
             for r in csv.DictReader(f)],
        )
    data = json.loads((d / "gstr2b.json").read_text())["data"]
    portal = []
    for b in data["docdata"]["b2b"]:
        for i in b["inv"]:
            it = i["items"][0]
            portal.append((tenant_id, PERIOD, b["ctin"], b["trdnm"], i["inum"], _date(i["dt"]), Decimal(str(it["txval"])),
                           Decimal(str(it["igst"])), Decimal(str(it["cgst"])), Decimal(str(it["sgst"])), _date(b["supfildt"]), i["itcavl"]))
    cur.executemany(
        "insert into portal_record (tenant_id, period, supplier_gstin, supplier_name, invoice_no, invoice_date, taxable,"
        " igst, cgst, sgst, supplier_filing_date, itc_available) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        portal,
    )
    cur.executemany(
        "insert into world_truth (tenant_id, period, book_row, portal_ctin, portal_inum, primary_cause, secondary_causes,"
        " correct_action, detail) values (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        [(tenant_id, PERIOD, t["book_row"], (t["portal_key"] or {}).get("ctin"), (t["portal_key"] or {}).get("inum"),
          t["primary_cause"], Jsonb(t["secondary_causes"]), t["correct_action"], Jsonb(t["detail"]))
         for t in json.loads((d / "truth.json").read_text())],
    )
    conn.execute("update tenant set gstin = %s where id = %s", (data["gstin"], tenant_id))


def ensure_world(conn, tenant_id: int, seed: int, n: int) -> None:
    if conn.execute("select 1 from book_record where tenant_id = %s limit 1", (tenant_id,)).fetchone():
        return
    with TemporaryDirectory() as tmp:
        write_files(build(seed, n), tmp)
        load_files(conn, tenant_id, tmp)
