"""Synthetic tenant-month: a purchase register, a GSTR-2B-style file and a truth file.

All randomness comes from one seeded random.Random, so a seed always gives the same bytes.
The GSTR-2B layout approximates the portal's JSON from memory of its public structure; the key
names have not been checked against a downloaded file (spec 01 assumption). Tax rates here are
arbitrary test values, not a statement of current GST rates.
"""
import argparse
import csv
import json
import random
from datetime import date
from pathlib import Path

from ..gstin import make_gstin

PERIOD = "2026-11"
RTNPRD = "112026"
FY = "26-27"
BUYER_STATE = "27"
STATES = ["27", "29", "24", "07", "33", "36"]
RATES = (5, 18)
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
FIRST = ["Shree", "Om", "Sai", "Kaveri", "Anand", "Bharat", "Lotus", "Metro", "Prime", "Rajdhani", "Surya", "Tara", "Uday", "Vikas", "Zenith", "Apex"]
KIND = ["Traders", "Industries", "Enterprises", "Logistics", "Packaging", "Steels", "Agencies", "Chemicals", "Textiles", "Foods"]
LEDGERS = ["Raw materials", "Packing materials", "Freight", "Repairs and maintenance", "Office supplies", "Professional fees"]

# Share of invoices carrying each planted cause.
SHARES = {"late": 0.04, "numfmt": 0.05, "valdiff": 0.03}

ACTIONS = {
    "MATCHED_OK": "claim",
    "SUP_LATE_FILING": "chase_supplier_and_defer_claim",
    "INV_NUMBER_FORMAT": "confirm_match_after_normalisation",
    "INV_VALUE_DIFF": "verify_invoice_then_request_amendment_or_fix_books",
}


def base_number(style, p, seq):
    return (f"INV-{seq}", f"{p}/{FY}/{seq:04d}", f"{FY}/{seq}", f"{p}{seq:05d}")[style]


def variant(kind, style, p, seq):
    f2 = FY.replace("-", "")
    table = {
        "leading_zeros": (f"INV-{seq:05d}", f"{p}/{FY}/{seq}", f"{FY}/{seq:05d}", f"{p}{seq}"),
        "separator": (f"INV/{seq}", f"{p}-{FY}-{seq:04d}", f"{FY}-{seq}", f"{p}-{seq:05d}"),
        "fy_compact": (None, f"{p}/{f2}/{seq:04d}", f"{f2}/{seq}", None),
        "fy_drop": (None, f"{p}/{seq:04d}", None, None),
        "fy_order": (None, None, f"{seq}/{FY}", None),
        "prefix_swap": (f"GST/2026/{seq}",) * 4,  # the hard case: INV-145 against GST/2026/145
        "case": (base_number(0, p, seq).lower(), base_number(1, p, seq).lower(), None, base_number(3, p, seq).lower()),
    }
    return table[kind][style]


KINDS = [k for k in ("leading_zeros", "separator", "fy_compact", "fy_drop", "fy_order", "prefix_swap", "case")]
KIND_STYLES = {k: [s for s in range(4) if variant(k, s, "ABC", 145)] for k in KINDS}


def tax(taxable, rate, intra):
    if intra:
        half = (taxable * rate + 100) // 200
        return 0, half, half
    return (taxable * rate + 50) // 100, 0, 0


def money(paise):
    return f"{paise // 100}.{paise % 100:02d}"


def fdate(d):
    return d.strftime("%d-%m-%Y")


def swap_digits(rng, rupees):
    s = str(rupees)
    for _ in range(20):
        i = rng.randrange(len(s) - 1)
        if s[i] != s[i + 1]:
            return int(s[:i] + s[i + 1] + s[i] + s[i + 2:])
    return rupees + 100


def build(seed: int, n: int = 812) -> dict:
    rng = random.Random(seed)
    names = [f"{a} {b}" for a in FIRST for b in KIND]
    rng.shuffle(names)
    pan = lambda: "".join(rng.choice(LETTERS) for _ in range(5)) + f"{rng.randint(0, 9999):04d}" + rng.choice(LETTERS)
    suppliers = []
    for i in range(60):
        state = rng.choice(STATES)
        suppliers.append(dict(
            name=names[i], gstin=make_gstin(state, pan()), state=state, style=i % 4,
            prefix="".join(rng.choice(LETTERS) for _ in range(3)), seq=rng.randint(1, 300), filing_day=rng.randint(1, 11),
        ))
    buyer = make_gstin(BUYER_STATE, pan())

    counts = {k: round(n * v) for k, v in SHARES.items()}
    causes = ["late"] * counts["late"] + ["numfmt"] * counts["numfmt"] + ["valdiff"] * counts["valdiff"]
    causes += ["clean"] * (n - len(causes))
    rng.shuffle(causes)

    recs, nk, nv = [], 0, 0
    for cause in causes:
        kind = vkind = None
        if cause == "numfmt":
            kind = KINDS[nk % len(KINDS)]
            nk += 1
        pool = [s for s in suppliers if kind is None or s["style"] in KIND_STYLES[kind]]
        s = rng.choice(pool)
        s["seq"] += rng.randint(1, 3)
        d = date(2026, 11, rng.randint(1, 30))
        rupees = max(500, round(rng.lognormvariate(9.5, 1.0)))
        taxable = rupees * 100 + rng.choice((0, 0, 0, 25, 50, 75))
        rate, intra = rng.choice(RATES), s["state"] == BUYER_STATE
        number = base_number(s["style"], s["prefix"], s["seq"])
        r = dict(s=s, d=d, taxable=taxable, rate=rate, intra=intra, book_no=number, portal_no=number,
                 portal_taxable=taxable, ledger=rng.choice(LEDGERS), cause=cause, detail={})
        if cause == "late":
            r["detail"] = {"supplier_filing_date": fdate(date(2026, 12, rng.randint(15, 25)))}
        elif cause == "numfmt":
            alt = variant(kind, s["style"], s["prefix"], s["seq"])
            side = "books" if rng.random() < 0.7 else "portal"
            r["book_no" if side == "books" else "portal_no"] = alt
            r["detail"] = {"variant": kind, "side": side, "hard": kind == "prefix_swap"}
        elif cause == "valdiff":
            vkind = ("rounding", "percent", "transposition")[nv % 3]
            nv += 1
            if vkind == "rounding":
                new = taxable + rng.randint(1, 9) * 100
            elif vkind == "percent":
                new = taxable * (100 + rng.choice((-5, -3, -2, -1, 1, 2, 3, 5))) // 100
            else:
                new = swap_digits(rng, rupees) * 100 + taxable % 100
            r["portal_taxable"] = new
            r["detail"] = {"kind": vkind, "delta_paise": new - taxable}
        recs.append(r)

    recs.sort(key=lambda r: (r["d"], r["s"]["name"], r["s"]["seq"]))
    register, truth, by_supplier = [], [], {}
    for row, r in enumerate(recs, 1):
        s = r["s"]
        igst, cgst, sgst = tax(r["taxable"], r["rate"], r["intra"])
        register.append(dict(
            row=row, supplier_name=s["name"], supplier_gstin=s["gstin"], invoice_no=r["book_no"], invoice_date=fdate(r["d"]),
            taxable=money(r["taxable"]), igst=money(igst), cgst=money(cgst), sgst=money(sgst),
            total=money(r["taxable"] + igst + cgst + sgst), ledger=r["ledger"],
        ))
        primary = {"late": "SUP_LATE_FILING", "numfmt": "INV_NUMBER_FORMAT", "valdiff": "INV_VALUE_DIFF", "clean": "MATCHED_OK"}[r["cause"]]
        action = ACTIONS[primary]
        if r["detail"].get("hard"):
            action = "confirm_match_manually"
        key = None
        if r["cause"] != "late":
            key = {"ctin": s["gstin"], "inum": r["portal_no"]}
            pi, pc, ps = tax(r["portal_taxable"], r["rate"], r["intra"])
            by_supplier.setdefault(s["gstin"], []).append((r["d"], r["portal_no"], dict(
                inum=r["portal_no"], typ="R", dt=fdate(r["d"]), val=round((r["portal_taxable"] + pi + pc + ps) / 100, 2),
                pos=BUYER_STATE, rev="N", itcavl="Y", diffprcnt=1,
                items=[dict(num=1, rt=r["rate"], txval=round(r["portal_taxable"] / 100, 2), igst=round(pi / 100, 2),
                            cgst=round(pc / 100, 2), sgst=round(ps / 100, 2), cess=0)],
            )))
        truth.append(dict(book_row=row, portal_key=key, primary_cause=primary, secondary_causes=[],
                          correct_action=action, detail=r["detail"]))

    b2b = []
    for s in sorted(suppliers, key=lambda s: s["gstin"]):
        if s["gstin"] in by_supplier:
            invs = [i for _, _, i in sorted(by_supplier[s["gstin"]], key=lambda t: (t[0], t[1]))]
            b2b.append(dict(ctin=s["gstin"], trdnm=s["name"], supprd=RTNPRD, supfildt=fdate(date(2026, 12, s["filing_day"])), inv=invs))
    gstr2b = {"data": {"gstin": buyer, "rtnprd": RTNPRD, "version": "1.0", "gendt": "14-12-2026", "docdata": {"b2b": b2b}}}
    return dict(buyer_gstin=buyer, register=register, gstr2b=gstr2b, truth=truth)


def write_files(world: dict, out) -> None:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "purchase_register.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(world["register"][0]), lineterminator="\n")
        w.writeheader()
        w.writerows(world["register"])
    for name, obj in (("gstr2b.json", world["gstr2b"]), ("truth.json", world["truth"])):
        (out / name).write_text(json.dumps(obj, sort_keys=True, indent=1) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--n", type=int, default=812)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    write_files(build(a.seed, a.n), a.out)
