#!/usr/bin/env python3
"""Drives the running app with the generated data and prints what it did against what was planted. Stdlib only.

    python3 testdata/e2e.py --label s1                 # books, human review, matching, imports, notices, reject files
    python3 testdata/e2e.py --label s1 --photos        # also reads invoices/img/*.png through the vision model slot
Run load.py first (README). The "ideal" column is what a careful accountant would want, not a promise the app makes.
"""
import argparse
import base64
import json
import os
import re
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent
PERIOD = "2026-11"
IDEAL = {
    "clean": "reconciled", "gstin_lower_spaces": "reconciled", "gstin_checksum": "reconciled", "gstin_missing": "reconciled", "gstin_zwsp": "reconciled", "gstin_o_for_0": "reconciled",
    "inv_case": "reconciled", "inv_trailing_space": "reconciled", "inv_nbsp": "reconciled", "inv_leading_zeros": "proposal", "inv_spaces": "proposal", "inv_sep": "proposal",
    "inv_fy_dropped": "proposal", "inv_partial": "proposal", "inv_prefix_swap": "proposal (hard)", "val_round": "mismatched", "val_pct": "mismatched", "val_transpose": "mismatched",
    "val_wrong_head": "mismatched", "date_swap": "reconciled", "date_text": "reconciled", "date_impossible": "reconciled", "date_future": "reconciled", "date_old": "reconciled",
    "total_typo": "reconciled", "amt_slash_dash": "reconciled", "amt_nil": "reconciled", "amt_dash_for_zero": "reconciled", "dup_exact": "copy flagged only_in_books(dup)",
    "dup_variant": "copy flagged only_in_books(dup)", "multi_rate": "reconciled", "ledger_blocked": "reconciled (claim blocked later)", "ledger_mixed": "reconciled (claim split later)",
    "same_no_other_supplier": "reconciled", "credit_note": "reconciled (known limit OI-009)", "only_books_late_filer": "only_in_books", "only_books_cancelled": "only_in_books",
    "only_books_composition": "only_in_books", "only_books_qrmp": "only_in_books", "only_books_ghost": "only_in_books", "only_portal_forgotten": "only_on_portal",
    "journal_part": "only_on_portal", "bulk_journal": "only_in_books", "rcm_unregistered": "taken out as RCM lead", "import_boe": "taken out as import",
}


class Api:
    def __init__(self, base):
        self.base, self.token = base, None

    def call(self, method, path, body=None):
        req = urllib.request.Request(self.base + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"content-type": "application/json", **({"authorization": "Bearer " + self.token} if self.token else {})})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.status, json.loads(r.read() or "null")
        except urllib.error.HTTPError as e:
            raw = e.read().decode(errors="replace")
            try:
                return e.code, json.loads(raw)
            except ValueError:
                return e.code, raw[:200]
        except Exception as e:  # connection reset on oversized bodies and the like
            return 0, str(e)[:200]


def upload(path: Path):
    if path.suffix == ".xlsx":
        return dict(name=path.name, period=PERIOD, base64=base64.b64encode(path.read_bytes()).decode())
    return dict(name=path.name, period=PERIOD, text=path.read_text(encoding="utf-8", errors="replace"))


def key(g, n):
    return (re.sub(r"\s|​", "", g or "").upper(), re.sub(r"\s", "", n or "").lower())


def head(t):
    print(f"\n=== {t}")


def books(api, truth):
    head("1. Four messy registers: preview, human confirms the column mapping, commit")
    for fname, t in truth["files"].items():
        p = HERE / "books" / fname
        s, prev = api.call("POST", "/api/intake/preview", upload(p))
        if s != 200:
            print(f"{fname}: preview {s} {prev}")
            continue
        prop = {c["header"]: (c["field"], c["how"]) for c in prev["columns"]}
        off = {h: f"{prop.get(h, (None,))[0]} -> {f}" for h, f in t["map"].items() if prop.get(h, (None,))[0] != f}
        print(f"{fname}: {prev['rows']} rows read. App's own proposal wrong or missing for {len(off)} of {len(t['map'])} columns" + (": " + "; ".join(f"{h!r} {v}" for h, v in off.items()) if off else ""))
        api.call("PUT", "/api/intake/mapping", {"columns": t["map"]})
        s, c = api.call("POST", "/api/intake/commit", upload(p))
        print(f"   commit {s}: {c}")


def review(api, truth):
    head("2. Human review queue: accept with the correct value, reject junk rows")
    s, q = api.call("GET", "/api/intake/review")
    seen, stats = set(), Counter()
    flags = Counter()
    for r in q:
        t = truth["files"].get(r["file"])
        row = t["rows"][r["row_no"] - 1] if t and r["row_no"] <= len(t["rows"]) else None
        seen.add((r["file"], r["row_no"]))
        for f in r["flags"]:
            flags[f] += 1
        if row is None:
            stats["unknown row"] += 1
        elif row["junk"]:
            api.call("POST", f"/api/intake/rows/{r['id']}/decision", {"decision": "reject"})
            stats["junk rejected"] += 1
        else:
            s, d = api.call("POST", f"/api/intake/rows/{r['id']}/decision", {"decision": "accept", "fix": row["fix"]} if row["fix"] else {"decision": "accept"})
            stats["accepted with fix" if row["fix"] else "accepted as is"] += 1
            if s != 200:
                stats["accept refused"] += 1
                print(f"   accept refused {r['file']} row {r['row_no']} {row['cases']}: {d}")
    print(f"   {len(q)} rows queued; flags: {dict(flags)}")
    print("   " + ", ".join(f"{k}: {v}" for k, v in stats.items()))
    silent = [(f, i + 1, row["cases"]) for f, t in truth["files"].items() for i, row in enumerate(t["rows"]) if row["fix"] and (f, i + 1) not in seen]
    print(f"   Planted errors the intake let straight into the books (no flag): {len(silent)}")
    for f, n, c in silent[:12]:
        print(f"      {f} row {n}: {c}")


def match(api, truth, month_id):
    head("3. Match against GSTR-2B")
    s, r = api.call("POST", f"/api/months/{month_id}/match")
    print("   ", r)
    s, ex = api.call("GET", f"/api/months/{month_id}/exceptions")
    rq = api.call("GET", f"/api/months/{month_id}/review-queue")[1]["items"]
    by = defaultdict(list)
    for i in ex["items"]:
        by[(i["side"],) + key(i["gstin"], i["invoice_no"])].append(i)
    prop = {key(p["book"]["gstin"], p["book"]["invoice_no"]) for p in rq if p["state"] == "pending"}
    table = defaultdict(Counter)
    for iid, inv in truth["invoices"].items():
        for cs in inv["cases"] or ["clean"]:
            if inv["in_books"]:
                k = key(inv["db_gstin"], inv["book_no"])
                got = by.get(("book",) + k)
                out = ("+".join(sorted({g["status"] + ("(dup)" if g["duplicate"] else "") for g in got})) if got else "reconciled")
                if k in prop:
                    out = "proposal pending"
                if out == "reconciled" and not inv["db_gstin"]:
                    out = "left the exceptions list (import/RCM lead)"
            elif inv["in_portal"]:
                k = key(inv["gstin"], inv["portal_no"])
                got = by.get(("portal",) + k)
                out = "+".join(sorted({g["status"] for g in got})) if got else "reconciled"
            else:
                continue
            table[cs][out] += 1
    print(f"   {'case':26}{'ideal':34}observed")
    for cs in sorted(table):
        print(f"   {cs:26}{IDEAL.get(cs, '?'):34}{dict(table[cs])}")


def others(api, truth, month_id):
    head("4. Customs records, reverse charge, notices")
    s, r = api.call("POST", "/api/import-records", json.loads((HERE / "portal/import_records.json").read_text()))
    print("   import records:", s, r)
    s, r = api.call("POST", "/api/import-records", json.loads((HERE / "portal/import_records_bad.json").read_text()))
    print("   bad import records (should be refused):", s, str(r)[:100])
    s, r = api.call("POST", f"/api/months/{month_id}/rcm-imports/run")
    print("   rcm/import run:", s, r)
    for f in sorted((HERE / "notices").glob("*.txt")):
        s, n = api.call("POST", "/api/notices", {"type": "DRC-01C", "month_id": month_id, "stated_excess": "100000" if f.name.startswith("5") else None})
        if s != 200:
            print("   notice create", s, n)
            continue
        s, r = api.call("POST", f"/api/notices/{n['id']}/text", {"text": f.read_text()})
        got = r.get("fields") if isinstance(r, dict) else r
        print(f"   {f.name}: {s} " + (f"applied={r.get('applied')} conflicts={[c['field'] for c in r.get('conflicts', [])]} not_found={r.get('not_found')}" if isinstance(r, dict) and s == 200 else str(r)[:150]))


def rejects(api):
    head("5. Files the app should refuse or handle gracefully")
    for p in sorted((HERE / "books" / "reject").iterdir()):
        s, r = api.call("POST", "/api/intake/preview", upload(p))
        msg = r if isinstance(r, str) else (r.get("detail") if isinstance(r, dict) and "detail" in r else f"read {r.get('rows')} rows, missing {r.get('missing')}")
        print(f"   {p.name:36}{s}  {str(msg)[:110]}")
    s, r = api.call("POST", "/api/intake/preview", upload(HERE / "books/reject/extra_columns_cannot_ignore.csv"))
    print("   extra_columns_cannot_ignore.csv maps invoice_no to:", [c["header"] for c in r["columns"] if c["field"] == "invoice_no"], "(the real bill number column is 'Supplier Invoice No')")
    for n in ("overflow_amount.csv", "hostile_strings.csv"):
        s, r = api.call("POST", "/api/intake/commit", upload(HERE / "books/reject" / n))
        print(f"   commit {n}: {s} {str(r)[:120]}")
    print("   (hostile_strings.csv has a 60-character invoice number, a formula-style name and script tags: 'clean' above means all were stored without a flag)")


def photos(api, month_id):
    head("6. Photos through the vision slot")
    cases = json.loads((HERE / "invoices/cases.json").read_text())
    fields = ("supplier_name", "supplier_gstin", "invoice_no", "invoice_date", "taxable", "igst", "cgst", "sgst", "total")
    ok = Counter()
    tot = Counter()
    silent = []
    for c in cases:
        p = HERE / "invoices" / "img" / Path(c["file"]).name
        if not p.exists():
            continue
        s, r = api.call("POST", "/api/intake/photo", dict(name=p.name, period=PERIOD, base64=base64.b64encode(p.read_bytes()).decode()))
        if s == 503:
            print("   vision slot unavailable:", r)
            return
        if s != 200:
            print(f"   {c['id']} {c['kind']}: {s} {str(r)[:100]}   (wanted: {c['expect']})")
            continue
        s2, f = api.call("GET", f"/api/intake/rows/{r['row_id']}/fields")
        got = {x["name"]: x for x in f["fields"]}
        wrong = []
        for n in fields:
            want = (c["fields"] or {}).get(n, "")
            have = (got[n]["value"] or "") if n in got else ""
            same = norm(n, have) == norm(n, want)
            tot[n] += 1
            ok[n] += same
            if not same:
                wrong.append(f"{n}: wanted {want!r} got {have!r} trust {got[n]['trust']:.2f}")
        print(f"   {c['id']} {c['kind']:22}{r['state']:7} flags={r['flags'][:4]} wrong={len(wrong)} (wanted: {c['expect']})")
        for w in wrong[:4]:
            print("        " + w)
        if r["state"] == "clean" and wrong:
            silent.append(c["id"])
    print("   field accuracy:", {n: f"{ok[n]}/{tot[n]}" for n in fields if tot[n]})
    print("   wrong values the app put straight into the books as clean:", silent or "none")
    api.call("POST", f"/api/months/{month_id}/match")


def norm(n, v):
    v = (v or "").strip()
    if n in ("taxable", "igst", "cgst", "sgst", "total"):
        t = re.sub(r"[^\d.\-]", "", v.replace("Rs.", ""))
        try:
            return round(float(t or 0))
        except ValueError:
            return v
    if n == "invoice_date":
        m = re.match(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})", v)
        return (int(m.group(1)), int(m.group(2))) if m else v
    return re.sub(r"\s", "", v).upper()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--photos", action="store_true")
    ap.add_argument("--password", default=os.environ.get("DEMO_PASSWORD"), help="the password load.py was run with; DEMO_PASSWORD if not given")
    a = ap.parse_args()
    if not a.password:
        ap.error("set DEMO_PASSWORD or pass --password")
    api = Api(a.api)
    s, r = api.call("POST", "/api/login", {"email": f"executive@{a.label}.test", "password": a.password})
    if s != 200:
        raise SystemExit(f"login failed {s}: {r}")
    api.token = r["token"]
    truth = json.loads((HERE / "truth.json").read_text())
    month_id = next(m["id"] for m in api.call("GET", "/api/months")[1] if m["period"] == PERIOD)
    if not a.photos:
        books(api, truth)
        review(api, truth)
        match(api, truth, month_id)
        others(api, truth, month_id)
        rejects(api)
    else:
        photos(api, month_id)
    print("\nmonths:", api.call("GET", "/api/months")[1])


if __name__ == "__main__":
    main()
