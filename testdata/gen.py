#!/usr/bin/env python3
"""Messy test data for the GST ITC reconciliation app. Fictional suppliers only. Same --seed, same bytes.

    python3 testdata/gen.py        # writes books/ portal/ notices/ invoices/ truth.json next to this file

Needs Python 3.9+ and openpyxl (for the .xlsx files only). Everything planted is listed in truth.json.
GSTR-2B layout follows the app's own world generator, not a portal download (the app says the same).
"""
import argparse
import copy
import csv
import hashlib
import io
import json
import random
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import Workbook

HERE = Path(__file__).parent
PERIOD, RTNPRD, BSTATE, FY = "2026-11", "112026", "27", "26-27"
CH = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
NBSP, ZWSP = " ", "​"
BUYER = "Kaveri Hardware & Packaging Pvt Ltd"
FILES = ["1_tally_purchase_register.csv", "2_busy_style_register.xlsx", "3_zoho_style_bills.json", "4_owner_typed_notebook.csv"]
CITY = {"27": ("Pune", "411019"), "24": ("Ahmedabad", "380015"), "29": ("Bengaluru", "560058"), "07": ("New Delhi", "110020"), "33": ("Chennai", "600032"),
        "36": ("Hyderabad", "500081"), "09": ("Kanpur", "208002"), "19": ("Kolkata", "700091"), "08": ("Jaipur", "302022"), "03": ("Ludhiana", "141003")}

# name, state, kind (n normal, late files after 2B cut-off, canc cancelled, comp composition, qrmp quarterly, unreg), usual ledger
SUPPLIERS = [
    ("Shree Ganesh Hardware Traders", "27", "n", "Raw materials"), ("Patel & Sons Steel Corporation", "24", "n", "Raw materials"),
    ("Jai Bharat Packaging Pvt Ltd", "27", "n", "Packing materials"), ("Om Sai Enterprises", "27", "n", "Office supplies"),
    ("Lakshmi Narayan Plastics", "33", "n", "Packing materials"), ("Mehta Brothers Logistics", "24", "n", "Freight inward"),
    ("Ananda Fasteners & Tools", "29", "n", "Raw materials"), ("Kumar Electricals", "36", "n", "Repairs and maintenance"),
    ("Rajdhani Corrugated Boxes Pvt Ltd", "07", "n", "Packing materials"), ("Sri Venkateswara Industrial Supplies", "36", "n", "Raw materials"),
    ("Bombay Paint House", "27", "n", "Repairs and maintenance"), ("Gupta Stationers & Printers", "09", "n", "Printing and stationery"),
    ("Sharma Engineering Works", "08", "n", "Repairs and maintenance"), ("Deccan Lubricants LLP", "27", "n", "Repairs and maintenance"),
    ("Eastern Adhesives Co.", "19", "n", "Raw materials"), ("Metro Office Solutions", "27", "n", "Office supplies"),
    ("Tara Chemicals Pvt Ltd", "24", "n", "Raw materials"), ("Khanna Auto Spares", "03", "n", "Repairs and maintenance"),
    ("Sunrise Safety Wear", "29", "n", "Office supplies"), ("Anand Tapes India Pvt Ltd", "27", "n", "Packing materials"),
    ("Kaveri Cargo Movers", "27", "n", "Freight inward"), ("Zenith Wires & Cables", "27", "late", "Raw materials"),
    ("Pioneer Springs Pvt Ltd", "29", "late", "Raw materials"), ("Apex Metal Works", "24", "canc", "Raw materials"),
    ("Narayan Canteen Services", "27", "comp", "Staff food and beverages"), ("Hari Om Rubber Products", "33", "qrmp", "Raw materials"),
    ("Surya Gaskets & Seals", "36", "qrmp", "Raw materials"), ("Vikas Road Carriers", "27", "unreg", "Freight (GTA)"),
]
PHOTO_SUPPLIERS = [  # fictional small vendors whose bills arrive as photos; (name, state, product kind)
    ("Balaji Bolt & Nut Stores", "27", "hw"), ("Gujarat Packwell Industries", "24", "pk"), ("Sri Lakshmi Electricals", "33", "el"),
    ("Mahavir Paper Mart", "27", "pa"), ("Chauhan Tools Centre", "07", "hw"), ("Royal Colour Chemicals", "24", "pa"),
    ("Sagar Lubricants & Oils", "29", "lu"), ("Pushpa Safety Equipments", "27", "pa"), ("Hindustan Wire Rope Co.", "19", "hw"),
    ("Shiv Shakti Plastic Works", "27", "pk"), ("Vijay Hardware Mart", "27", "hw"), ("National Pipe Fittings", "36", "hw"),
]
GOODS = {  # description, HSN, unit, rate range in rupees
    "hw": [("MS hex bolt M12 x 60 zinc plated", "7318", "Nos", (8, 14)), ("MS angle 40x40x5 mm", "7216", "Kg", (58, 72)), ("Welding rod 3.15 mm", "8311", "Box", (420, 560))],
    "pk": [("5-ply corrugated box 450x300x250", "4819", "Nos", (38, 62)), ("BOPP tape 48 mm x 100 m", "3919", "Roll", (62, 95)), ("LDPE bag 12x18 in", "3923", "Kg", (118, 150))],
    "el": [("PVC insulated copper wire 2.5 sq mm", "8544", "Coil", (1650, 2100)), ("MCB 32A double pole", "8536", "Nos", (410, 560)), ("LED batten 20W", "9405", "Nos", (240, 340))],
    "pa": [("A4 copier paper 75 gsm", "4802", "Ream", (205, 245)), ("Industrial enamel paint 20 L", "3208", "Drum", (4200, 5400)), ("Safety gloves cotton", "6116", "Pair", (22, 38))],
    "lu": [("Gear oil 90 grade 20 L", "2710", "Drum", (3100, 3900)), ("Grease lithium 18 kg", "2710", "Pail", (2300, 2900)), ("Hydraulic oil 68 grade 210 L", "2710", "Drum", (16500, 19500))],
}
BLOCKED = ["Motor vehicle repairs", "Staff food and beverages", "Club membership", "Vehicle R&M", "Canteen / staff welfare"]
MIXED = ["Common inputs (taxable and exempt use)", "Common input services - mixed use"]
PAYLESS = {"27": "Maharashtra", "24": "Gujarat", "29": "Karnataka", "07": "Delhi", "33": "Tamil Nadu", "36": "Telangana", "09": "Uttar Pradesh", "19": "West Bengal", "08": "Rajasthan", "03": "Punjab"}


def chk(s):
    t = 0
    for i, c in enumerate(s):
        p = CH.index(c) * (1 if i % 2 == 0 else 2)
        t += p // 36 + p % 36
    return CH[(36 - t % 36) % 36]


def gst(state, pan):
    b = f"{state}{pan}1Z"
    return b + chk(b)


def tax(taxable, rate, intra):
    if intra:
        h = (taxable * rate + 100) // 200
        return 0, h, h
    return (taxable * rate + 50) // 100, 0, 0


def plain(p):
    s = "-" if p < 0 else ""
    return f"{s}{abs(p) // 100}.{abs(p) % 100:02d}"


def ind(p):  # Indian digit grouping: 1,23,456.78
    r, ps = divmod(abs(p), 100)
    s = str(r)
    if len(s) > 3:
        head, tail, parts = s[:-3], s[-3:], []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        s = ",".join(([head] if head else []) + parts + [tail])
    return f"{s}.{ps:02d}"


def words(rupees):
    ones = "Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen Sixteen Seventeen Eighteen Nineteen".split()
    tens = "_ _ Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()

    def two(n):
        return ones[n] if n < 20 else tens[n // 10] + (" " + ones[n % 10] if n % 10 else "")

    def three(n):
        return (ones[n // 100] + " Hundred" + (" " if n % 100 else "") if n >= 100 else "") + (two(n % 100) if n % 100 else "")

    out = []
    for div, name in ((10**7, "Crore"), (10**5, "Lakh"), (1000, "Thousand")):
        if rupees >= div:
            out.append(two(rupees // div) + " " + name)
            rupees %= div
    if rupees:
        out.append(three(rupees))
    return " ".join(out) + " Rupees Only"


def numstr(style, pre, seq):
    return (f"INV-{seq}", f"{pre}/{FY}/{seq:04d}", f"{FY}/{seq}", f"{pre}{seq:05d}", f"{seq}", f"SI/26/{seq}")[style]


def variant(kind, base, seq):
    tail = re.search(r"\d+$", base)
    if kind == "leading_zeros":
        return re.sub(r"\d+$", lambda m: "00" + m.group(), base)
    if kind == "case":
        return base.lower() if base.lower() != base else base + "a"
    if kind == "spaces":
        return re.sub(r"[-/]", " ", base) if re.search(r"[-/]", base) else "INV " + base
    if kind == "sep":
        return base.replace("-", "/") if "-" in base else base.replace("/", "-") if "/" in base else "INV-" + base
    if kind == "trailing_space":
        return base + " "
    if kind == "fy_dropped":
        v = base.replace(f"{FY}/", "").replace(f"{FY}-", "")
        return v if v != base else "INV-" + base
    if kind == "partial":
        return tail.group().lstrip("0") if tail else base
    if kind == "nbsp":
        return re.sub(r"[-/]", NBSP, base) if re.search(r"[-/]", base) else "INV" + NBSP + base
    return f"GST/2026/{seq}"  # prefix_swap


def swap_digits(rng, rupees):
    s = str(rupees)
    for _ in range(30):
        i = rng.randrange(len(s) - 1)
        if s[i] != s[i + 1]:
            return int(s[:i] + s[i + 1] + s[i] + s[i + 2:])
    return rupees + 100


class World:
    def __init__(self, seed):
        self.rng = rng = random.Random(seed)
        pan = lambda typ, nm: "".join(rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ") for _ in range(3)) + typ + nm[0].upper() + f"{rng.randint(1000, 9999)}" + rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ")
        self.buyer = gst(BSTATE, pan("C", BUYER))
        self.sup, self.invs, self.counter = [], [], 0
        for i, (nm, st, kind, led) in enumerate(SUPPLIERS):
            typ = "C" if re.search(r"Pvt|Ltd", nm) else "F" if re.search(r"LLP|Co\.|Sons|Brothers|&", nm) else "P"
            self.sup.append(dict(name=nm, state=st, kind=kind, ledger=led, gstin="" if kind == "unreg" else gst(st, pan(typ, nm)), style=i % 6,
                                 pre="".join(rng.choice("ABCDEFGHKLMNPRSTV") for _ in range(3)), seq=rng.randint(1, 300), filed=rng.randint(1, 11), einv=i % 3 == 0))
        self.psup = [dict(name=nm, state=st, goods=g, gstin=gst(st, pan("P", nm)), style=i % 6, pre="".join(rng.choice("ABCDEFGHKLMNPRSTV") for _ in range(3)), seq=rng.randint(1, 90))
                     for i, (nm, st, g) in enumerate(PHOTO_SUPPLIERS)]

    def make(self, sup, d=None, rupees=None, rate=None, no=None):
        rng = self.rng
        sup["seq"] += rng.randint(1, 3)
        self.counter += 1
        d = d or date(2026, 11, rng.randint(1, 30))
        rupees = rupees or max(800, round(rng.lognormvariate(9.8, 1.0)))
        rate = rate if rate is not None else rng.choice((18, 18, 18, 5))
        inv = dict(id=f"T{self.counter:03d}", sup=sup, no=no or numstr(sup["style"], sup["pre"], sup["seq"]), date=d, items=[(rate, rupees * 100 + rng.choice((0, 0, 0, 25, 50, 75)))],
                   ledger=sup["ledger"], cases=[], fix=None, neg=False, doc="inv", extra_books=[])
        self.derive(inv)
        self.invs.append(inv)
        return inv

    def derive(self, inv):
        intra = inv["sup"]["state"] == BSTATE
        t = [tax(tx, rt, intra) for rt, tx in inv["items"]]
        inv["taxable"] = sum(tx for _, tx in inv["items"])
        inv["igst"], inv["cgst"], inv["sgst"] = (sum(x[i] for x in t) for i in range(3))
        inv["total"] = inv["taxable"] + inv["igst"] + inv["cgst"] + inv["sgst"]
        s = inv["sup"]
        inv["book"] = dict(name=s["name"], gstin=s["gstin"], no=inv["no"], date=inv["date"], taxable=inv["taxable"], igst=inv["igst"], cgst=inv["cgst"], sgst=inv["sgst"],
                           total=inv["total"], ledger=inv["ledger"], narr="", raw={}, file=None)
        inv["portal"] = dict(gstin=s["gstin"], name=s["name"].upper(), no=inv["no"], date=inv["date"], items=[(rt, tx) + tax(tx, rt, intra) for rt, tx in inv["items"]],
                             filed=date(2026, 12, s["filed"]), itc="Y", doc="inv", einv=s["einv"])


def build(seed):
    W = World(seed)
    rng = W.rng
    normal = [s for s in W.sup if s["kind"] == "n"]
    base = [W.make(rng.choice(normal)) for _ in range(150)]
    for inv in rng.sample(base, 8):  # booked this month, invoice dated last month: ordinary life
        inv["date"] = date(2026, 10, rng.randint(18, 31))
        inv["book"]["date"] = inv["portal"]["date"] = inv["date"]
    pool = [i for i in base]
    rng.shuffle(pool)

    def take(n, tag):
        got = [pool.pop() for _ in range(n)]
        for g in got:
            g["cases"].append(tag)
        return got

    # --- identity mess on the books side
    for inv in take(4, "gstin_lower_spaces"):
        g = inv["book"]["gstin"]
        inv["book"]["gstin"] = (g[:2] + " " + g[2:12] + " " + g[12:]).lower()
    for tag, n in (("gstin_checksum", 3), ("gstin_missing", 3), ("gstin_zwsp", 1), ("gstin_o_for_0", 2)):
        for inv in take(n, tag):
            g = inv["book"]["gstin"]
            inv["fix"] = {"supplier_gstin": g}
            inv["book"]["gstin"] = {"gstin_checksum": g[:-1] + CH[(CH.index(g[-1]) + 1) % 36], "gstin_missing": "", "gstin_zwsp": g[:7] + ZWSP + g[7:],
                                    "gstin_o_for_0": g.replace("0", "O", 1) if "0" in g[2:] else g[:12] + "I" + g[13:]}[tag]
    # --- invoice number mess
    for kind, n in (("leading_zeros", 2), ("case", 2), ("spaces", 2), ("sep", 2), ("trailing_space", 2), ("fy_dropped", 2), ("partial", 2), ("nbsp", 1), ("prefix_swap", 2)):
        for inv in take(n, "inv_" + kind):
            inv["book"]["no"] = variant(kind, inv["no"], inv["sup"]["seq"])
    # --- value mess on the portal side (the supplier filed something different)
    for kind, n in (("round", 2), ("pct", 3), ("transpose", 2)):
        for inv in take(n, "val_" + kind):
            rt, tx = inv["items"][0]
            new = {"round": tx + rng.randint(1, 9) * 100, "pct": tx * (100 + rng.choice((-5, -3, -2, 2, 3, 5))) // 100, "transpose": swap_digits(rng, tx // 100) * 100 + tx % 100}[kind]
            inv["portal"]["items"] = [(rt, new) + tax(new, rt, inv["sup"]["state"] == BSTATE)]
    for inv in take(2, "val_wrong_head"):
        b = inv["book"]
        if inv["igst"]:
            b["cgst"] = b["sgst"] = inv["igst"] // 2
            b["igst"] = 0
            b["total"] = b["taxable"] + b["cgst"] + b["sgst"]
        else:
            b["igst"], b["cgst"], b["sgst"] = inv["cgst"] + inv["sgst"], 0, 0
    # --- date mess
    for inv in take(3, "date_swap"):  # typed month-first: reads as another real date, so nothing flags it
        dd = rng.choice([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12])
        inv["date"] = inv["book"]["date"] = inv["portal"]["date"] = date(2026, 11, dd)
        inv["book"]["raw"]["date"] = f"11-{dd:02d}-2026"
    for tag, n in (("date_text", 2), ("date_impossible", 2), ("date_future", 1), ("date_old", 1)):
        for inv in take(n, tag):
            d = inv["date"]
            inv["fix"] = {"invoice_date": d.strftime("%d-%m-%Y")}
            inv["book"]["raw"]["date"] = {"date_text": f"{d.strftime('%b')} {d.day}, 2026", "date_impossible": "31-11-2026", "date_future": f"{d.day:02d}-12-2026", "date_old": f"{d.day:02d}-11-2019"}[tag]
    # --- amount mess
    for inv in take(3, "total_typo"):
        inv["fix"] = {"total": plain(inv["total"])}
        inv["book"]["total"] += 100000
    for tag, n in (("amt_slash_dash", 3), ("amt_nil", 2), ("amt_dash_for_zero", 3)):
        for inv in take(n, tag):
            if tag == "amt_slash_dash":
                inv["fix"] = {"taxable": plain(inv["taxable"])}
                inv["book"]["raw"]["taxable"] = ind(inv["taxable"])[:-3] + "/-"
            else:
                z = next(h for h in ("igst", "cgst", "sgst") if not inv[h])
                inv["fix"] = {z: "0"}
                inv["book"]["raw"][z] = "NIL" if tag == "amt_nil" else "-"
    # --- the same bill booked twice (second copy lands in a different file)
    for tag, n in (("dup_exact", 3), ("dup_variant", 2)):
        for inv in take(n, tag):
            c = copy.deepcopy(inv["book"])
            if tag == "dup_variant":
                c["no"] = variant("trailing_space", inv["no"], 0) if rng.random() < .5 else variant("case", inv["no"], 0)
            inv["extra_books"].append(c)
    for inv in take(3, "multi_rate"):  # one register line, two tax rates on the portal
        tx = inv["items"][0][1]
        inv["items"] = [(18, tx * 6 // 10 // 100 * 100), (5, tx - tx * 6 // 10 // 100 * 100)]
        W.derive(inv)
    # --- ledger mess (the claim, not the match, is what changes)
    for tag, names, n in (("ledger_blocked", BLOCKED, 5), ("ledger_mixed", MIXED, 2)):
        for k, inv in enumerate(take(n, tag)):
            inv["ledger"] = inv["book"]["ledger"] = names[k % len(names)]
    for inv in take(3, "same_no_other_supplier"):  # two real bills that look like a duplicate
        o = W.make(rng.choice([s for s in normal if s is not inv["sup"]]), d=inv["date"], no=inv["no"])
        o["cases"].append("same_no_other_supplier")
    # --- credit notes: supplier issued, shows under CDNR on the portal
    for k in range(3):
        o = W.make(rng.choice(normal), rupees=rng.randint(1500, 20000))
        o["no"] = f"CN/{o['sup']['seq']}"
        o["doc"], o["neg"], o["cases"] = "cn", True, ["credit_note"]
        o["book"]["no"] = o["portal"]["no"] = o["no"]
        o["portal"]["doc"] = "cn"
        o["book"]["neg"] = True
    # --- one side only
    for tag, kinds, n in (("only_books_late_filer", ("late",), 8), ("only_books_cancelled", ("canc",), 3), ("only_books_composition", ("comp",), 2), ("only_books_qrmp", ("qrmp",), 4)):
        for _ in range(n):
            o = W.make(rng.choice([s for s in W.sup if s["kind"] in kinds]))
            o["portal"] = None
            o["cases"].append(tag)
            if tag == "only_books_composition":
                o["ledger"] = o["book"]["ledger"] = "Staff food and beverages"
    for _ in range(3):
        o = W.make(rng.choice(normal))
        o["portal"] = None
        o["cases"].append("only_books_ghost")
    for _ in range(5):
        o = W.make(rng.choice(normal))
        o["book"] = None
        o["cases"].append("only_portal_forgotten")
    sup = rng.choice(normal)  # five portal lines, one journal line in the books
    parts = [W.make(sup, rupees=rng.randint(2000, 9000)) for _ in range(5)]
    for p in parts:
        p["book"] = None
        p["cases"].append("journal_part")
    j = W.make(sup)
    j["no"] = j["book"]["no"] = "JV/114"
    j["portal"] = None
    j["items"] = [(18, sum(p["taxable"] for p in parts))]
    W.derive(j)
    j["portal"] = None
    j["book"]["narr"] = "Being purchases from various bills as per list"
    j["cases"].append("bulk_journal")
    un = [s for s in W.sup if s["kind"] == "unreg"][0]
    for k, (led, nar) in enumerate((("Freight (GTA)", "Freight bill, GTA, no GST charged"), ("Legal fees", "Advocate fee, reverse charge"), ("Freight (GTA)", "Transport bill RCM"))):
        o = W.make(un, rate=0, rupees=rng.randint(6000, 30000))
        o["portal"], o["ledger"] = None, led
        o["book"].update(ledger=led, narr=nar)
        o["cases"].append("rcm_unregistered")
    boes = []
    for k in range(2):
        o = W.make(W.sup[0], rate=0, rupees=rng.randint(120000, 480000))
        no = f"BOE/{rng.randint(1000000, 9999999)}"
        igst = o["taxable"] * 18 // 100
        o.update(no=no, igst=igst, total=o["taxable"] + igst, portal=None, ledger="Imported raw materials", cases=["import_boe"])
        o["book"].update(name="", gstin="", no=no, igst=igst, total=o["total"], ledger="Imported raw materials", narr="Bill of entry")
        boes.append(dict(boe_no=no, icegate_date=date(2026, 11, 8 + 3 * k).isoformat(), igst=plain(igst)))
        if k == 1:
            o["book"]["no"] = no.replace("/", " ")  # booked as 'BOE 1234567'
    boes.append(dict(boe_no="BOE/9999001", icegate_date="2026-11-21", igst="31250.00"))  # on customs record, never booked
    return W, boes


# ----------------------------------------------------------------------------- books files

def alias(rng, name):
    return rng.choice([name, name, name, name.upper(), "M/s " + name, name[:24], name.replace("&", "and"), name.lower(), re.sub(r"\b(Pvt|Ltd|LLP)\b\.?", "", name).strip()])


def money(p, style, rng):
    if style == "plain":
        return plain(p)
    if style == "in":
        return ("(" + ind(p) + ")") if p < 0 else ind(p)
    if style == "cr":
        return ind(-p) + " Cr" if p < 0 else ind(p)
    if style == "rs":
        return "Rs. " + ind(p) if p >= 0 else "(" + ind(-p) + ")"
    if style == "sym":
        return "₹" + ind(p) if p >= 0 else "-₹" + ind(-p)
    return float(p) / 100 if p >= 0 else float(p) / 100


def col_val(b, f, style, rng, zero=""):
    if f in b["raw"]:
        return b["raw"][f]
    v = b[f]
    if b.get("neg") and f in ("taxable", "igst", "cgst", "sgst", "total"):
        v = -v
    if f in ("igst", "cgst", "sgst") and v == 0:
        return zero
    return money(v, style, rng)


def write_books(W, out):
    rng = random.Random(7)
    rows = []  # (file idx, row dict, inv)
    for inv in W.invs:
        for b in ([inv["book"]] if inv["book"] else []) + inv["extra_books"]:
            rows.append([None, b, inv, b is not inv["book"]])
    rng.shuffle(rows)
    for r in sorted(rows, key=lambda x: x[3]):  # originals first, so a duplicate can be sent to a different file
        b, inv = r[1], r[2]
        r[0] = rng.choices(range(4), (40, 30, 20, 10))[0]
        if "credit_note" in inv["cases"]:
            r[0] = rng.choice((0, 1))
        if "gstin_zwsp" in inv["cases"] or inv["cases"] == ["import_boe"]:
            r[0] = 0
        if inv["cases"] == ["rcm_unregistered"]:
            r[0] = 3
        if r[3]:
            r[0] = (next(x for x in rows if x[2] is inv and not x[3])[0] + 1) % 4
    truth = {}
    per = [[] for _ in range(4)]
    for fi, b, inv, dup in sorted(rows, key=lambda x: (x[0], x[2]["date"] if not isinstance(x[1]["date"], str) else x[2]["date"], x[2]["id"])):
        per[fi].append((b, inv, dup))

    def trow(b, inv, dup, junk=False):
        fix = None if (dup or junk) else inv["fix"]
        return dict(inv=inv["id"] if not junk else None, cases=([] if junk else (inv["cases"] + (["duplicate_copy"] if dup else []))), junk=junk, fix=fix, gstin=inv["sup"]["gstin"] if not junk else "", book_no=None if junk else b["no"])

    # File 1: Tally-style CSV. Title block above the header, d-Mon-yy dates, Indian digit grouping, a Grand Total row at the end.
    t1, f = [], io.StringIO()
    w = csv.writer(f, lineterminator="\n")
    for line in (BUYER, "Purchase Register", "1-Nov-26 to 30-Nov-26", ""):
        w.writerow([line])
    w.writerow(["Date", "Particulars", "Voucher No.", "Supplier Inv. No.", "GSTIN/UIN", "Gross Total", "Taxable Value", "Input CGST", "Input SGST", "Input IGST", "Ledger", "Narration"])
    gt = 0
    for b, inv, dup in per[0]:
        d = b["date"]
        ds = b["raw"]["date"] if "date" in b["raw"] else f"{d.day}-{d.strftime('%b-%y')}"
        sty = "cr" if b.get("neg") else "in"
        w.writerow([ds, alias(rng, b["name"]) if b["name"] else "Import - Customs", f"PV/{FY}/{rng.randint(1, 9999):04d}", b["no"], b["gstin"], col_val(b, "total", sty, rng), col_val(b, "taxable", sty, rng),
                    col_val(b, "cgst", sty, rng), col_val(b, "sgst", sty, rng), col_val(b, "igst", sty, rng), b["ledger"], b["narr"]])
        t1.append(trow(b, inv, dup))
        gt += b["total"]
    w.writerow(["", "Grand Total", "", "", "", ind(gt), "", "", "", "", "", ""])
    t1.append(trow(None, dict(id=None, sup=dict(gstin=""), cases=[], fix=None), False, junk=True))
    (out / "books" / FILES[0]).write_text(f.getvalue(), encoding="utf-8")
    truth[FILES[0]] = dict(map={"Date": "invoice_date", "Particulars": "supplier_name", "Voucher No.": "narration", "Supplier Inv. No.": "invoice_no", "GSTIN/UIN": "supplier_gstin",
                                "Gross Total": "total", "Taxable Value": "taxable", "Input CGST": "cgst", "Input SGST": "sgst", "Input IGST": "igst", "Ledger": "ledger"}, rows=t1)

    # File 2: Busy-style Excel. Serial dates, numbers as numbers, a stray blank row, sub-total rows, a footer, "Net Amt" the app cannot place.
    wb = Workbook()
    ws = wb.active
    ws.append([BUYER.upper()])
    ws.append(["Purchase Register - Nov 2026 (GST)"])
    ws.append([])
    ws.append(["Bill Date", "Party Name", "GST No", "Bill No", "Basic Amt", "CGST", "SGST", "IGST", "Net Amt"])
    t2 = []
    for k, (b, inv, dup) in enumerate(per[1]):
        if k and k % 22 == 0:
            ws.append(["", "Sub Total", "", "", 0, 0, 0, 0, 0])
            t2.append(trow(None, dict(id=None, sup=dict(gstin=""), cases=[], fix=None), False, junk=True))
        if k == 9:
            ws.append([])
        d = b["date"]
        dv = b["raw"]["date"] if "date" in b["raw"] else (d if rng.random() < .7 else d.strftime("%d/%m/%Y"))
        sg = -1 if b.get("neg") else 1

        def num(f):
            if f in b["raw"]:
                return b["raw"][f]
            return b[f] * sg / 100 if (b[f] or f == "taxable") else rng.choice((0, 0, None))
        ws.append([dv, alias(rng, b["name"]) if b["name"] else "Customs - Bill of Entry", b["gstin"], int(b["no"]) if b["no"].isdigit() else b["no"], num("taxable"), num("cgst"), num("sgst"), num("igst"), b["total"] * sg / 100])
        if isinstance(dv, date):
            ws.cell(ws.max_row, 1).number_format = "dd-mm-yyyy"
        t2.append(trow(b, inv, dup))
    ws.append([])
    ws.append(["Prepared by: Accounts", "", "", "Checked by:"])
    wb.save(out / "books" / FILES[1])
    truth[FILES[1]] = dict(map={"Bill Date": "invoice_date", "Party Name": "supplier_name", "GST No": "supplier_gstin", "Bill No": "invoice_no", "Basic Amt": "taxable", "CGST": "cgst", "SGST": "sgst", "IGST": "igst", "Net Amt": "total"}, rows=t2)
    # the footer row is a data row for the reader (it has two cells): keep truth in step
    t2.append(trow(None, dict(id=None, sup=dict(gstin=""), cases=[], fix=None), False, junk=True))

    # File 3: Zoho-style JSON. Float noise, nulls for zero tax, a "Bill#" header the app's word rules do not recognise.
    t3, js = [], []
    for b, inv, dup in per[2]:
        sg = -1 if b.get("neg") else 1
        d = b["date"]
        noise = lambda p: None if p == 0 else (b["raw"].get("_") or round(p * sg / 100 * 1.0000000000001, 12))
        js.append({"Bill Date": b["raw"]["date"] if "date" in b["raw"] else d.isoformat(), "Bill#": b["no"], "Vendor Name": alias(rng, b["name"]) if b["name"] else "Customs",
                   "GST Identification Number (GSTIN)": b["gstin"], "Sub Total": b["raw"].get("taxable", round(b["taxable"] * sg / 100, 2)), "CGST": b["raw"].get("cgst", noise(b["cgst"])),
                   "SGST": b["raw"].get("sgst", noise(b["sgst"])), "IGST": b["raw"].get("igst", noise(b["igst"])), "Total": round(b["total"] * sg / 100, 2), "Account": b["ledger"]})
        t3.append(trow(b, inv, dup))
    (out / "books" / FILES[2]).write_text(json.dumps({"code": 0, "bills": js}, indent=1, ensure_ascii=False), encoding="utf-8")
    truth[FILES[2]] = dict(map={"Bill Date": "invoice_date", "Bill#": "invoice_no", "Vendor Name": "supplier_name", "GST Identification Number (GSTIN)": "supplier_gstin", "Sub Total": "taxable",
                                "CGST": "cgst", "SGST": "sgst", "IGST": "igst", "Total": "total", "Account": "ledger"}, rows=t3)

    # File 4: the owner's notebook typed up. Cryptic headers, one lump "GST Amt", Hindi names, blank GSTIN, 5/11 with no year, Rs and /- everywhere.
    hindi = ["श्री गणेश ट्रेडर्स", "जय भारत पैकेजिंग", "ओम साई एंटरप्राइजेज"]
    f, t4 = io.StringIO(), []
    w = csv.writer(f, lineterminator="\r\n")
    w.writerow(["Party", "GST", "Bill", "Dt", "Amt before GST", "GST Amt", "Total"])
    for k, (b, inv, dup) in enumerate(per[3]):
        d = b["date"]
        gv = (b["raw"]["date"] if "date" in b["raw"] else rng.choice((f"{d.day}/{d.month}", d.strftime("%d-%m-%y"), d.strftime("%d-%m-%y"), d.strftime("%d/%m/%Y"))))
        tx = b["igst"] + b["cgst"] + b["sgst"]
        ts = rng.choice(("plain", "rs", "plain"))
        sg = -1 if b.get("neg") else 1
        nm = hindi[k % 3] if k % 5 == 0 else alias(rng, b["name"]).lower() if b["name"] else "customs"
        w.writerow([nm, "" if (k % 7 == 3 and b["gstin"] and not inv["cases"]) else b["gstin"], b["no"], gv, b["raw"].get("taxable", money(b["taxable"] * sg, ts, rng)), money(tx * sg, ts, rng), money(b["total"] * sg, ts, rng)])
        t4.append(trow(b, inv, dup))
        if re.fullmatch(r"\d{1,2}/\d{1,2}", gv):
            t4[-1]["fix"] = {**(t4[-1]["fix"] or {}), "invoice_date": d.strftime("%d-%m-%Y")}
        if k == 4:
            w.writerow([])
    (out / "books" / FILES[3]).write_text(f.getvalue(), encoding="utf-8")
    truth[FILES[3]] = dict(map={"Party": "supplier_name", "GST": "supplier_gstin", "Bill": "invoice_no", "Dt": "invoice_date", "Amt before GST": "taxable", "GST Amt": "igst", "Total": "total"}, rows=t4)
    return truth


def write_rejects(out):
    r = out / "books" / "reject"
    r.mkdir(exist_ok=True)
    H = "Date,Party,GSTIN,Invoice No,Taxable Value,CGST,SGST,IGST,Total"
    g = gst("24", "AAFCS1234K")
    (r / "dup_header.csv").write_text("Date,Invoice No,Invoice No,GSTIN,Taxable Value\n05-11-2026,A1,A1,%s,1000\n" % g)
    (r / "empty.csv").write_text("")
    (r / "header_only.csv").write_text(H + "\n")
    (r / "semicolon_delimited.csv").write_text(H.replace(",", ";") + "\n05-11-2026;Test Traders;%s;INV-1;1000,00;90,00;90,00;0,00;1180,00\n" % g)
    (r / "tab_separated.txt").write_text(H.replace(",", "\t") + "\n05-11-2026\tTest Traders\t%s\tINV-1\t1000.00\t90\t90\t0\t1180\n" % g)
    (r / "invoice.pdf").write_bytes(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n")
    (r / "tally_export.xml").write_text('<?xml version="1.0"?><ENVELOPE><BODY><DATA><TALLYMESSAGE><VOUCHER VOUCHERTYPENAME="Purchase"><DATE>20261105</DATE></VOUCHER></TALLYMESSAGE></DATA></BODY></ENVELOPE>')
    (r / "old_format.xls").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 512)
    (r / "nested_line_items.json").write_text(json.dumps({"bills": [{"bill_number": "INV-9", "vendor_name": "Test Traders", "gstin": g, "date": "2026-11-05",
                                                                    "line_items": [{"name": "Bolt", "rate": 10, "quantity": 5}, {"name": "Nut", "rate": 4, "quantity": 5}], "sub_total": 70}]}))
    H = H.replace("Party", "Party Name")
    (r / "overflow_amount.csv").write_text(H + f"\n05-11-2026,Overflow Co,{g},OVF-1,99999999999999999.99,0,0,0,99999999999999999.99\n")
    (r / "hostile_strings.csv").write_text(
        H + "\n" + "\n".join([f"05-11-2026,\"'; drop table book_record;--\",{g},SQL-1,1000,90,90,0,1180",
                              f"05-11-2026,<script>alert(1)</script>,{g},XSS-1,1000,90,90,0,1180",
                              f"05-11-2026,\"=cmd|' /C calc'!A0\",{g},CSV-1,1000,90,90,0,1180",
                              f"05-11-2026,Long Number Co,{g},{'X' * 60},1000,90,90,0,1180",
                              f"05-11-2026,Unicode Co,{g},बिल-१२३,1000,90,90,0,1180"]) + "\n")
    # extra columns the app cannot ignore: it proposes a field for 'Voucher Type' and 'Reference No' by their words
    (r / "extra_columns_cannot_ignore.csv").write_text("Date,Party,Voucher Type,Reference No,Supplier Invoice No,GSTIN,Taxable Value,CGST,SGST,IGST,Total\n05-11-2026,Test Traders,Purchase,R-77,INV-1,%s,1000,90,90,0,1180\n" % g)
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws.append(["Purchase summary Nov 2026"])
    ws.append(["Total purchases", 118000])
    ws2 = wb.create_sheet("Register")
    ws2.append(H.split(","))
    ws2.append(["05-11-2026", "Test Traders", g, "INV-1", 1000, 90, 90, 0, 1180])
    wb.save(r / "data_on_second_sheet.xlsx")
    wb = Workbook()
    ws = wb.active
    ws.append(H.split(","))
    for i in range(20050):
        ws.append(["05-11-2026", "Bulk Traders", g, f"B-{i}", 1000, 90, 90, 0, 1180])
    wb.save(r / "too_many_rows.xlsx")
    good = (out / "books" / FILES[1]).read_bytes()
    (r / "corrupt.xlsx").write_bytes(good[: len(good) // 2])


# ----------------------------------------------------------------------------- portal, notices, imports

def write_portal(W, out, photo_rows):
    b2b, cdnr = {}, {}
    rows = [i["portal"] for i in W.invs if i["portal"]] + photo_rows
    for p in sorted(rows, key=lambda p: (p["gstin"], p["date"], p["no"])):
        sup = next((s for s in W.sup + W.psup if s["gstin"] == p["gstin"]), None)
        items = [dict(num=k + 1, rt=rt, txval=round(tx / 100, 2), igst=round(i / 100, 2), cgst=round(c / 100, 2), sgst=round(s / 100, 2), cess=0) for k, (rt, tx, i, c, s) in enumerate(p["items"])]
        val = round(sum(tx + i + c + s for _, tx, i, c, s in p["items"]) / 100, 2)
        d = p["date"].strftime("%d-%m-%Y")
        filed = (p.get("filed") or date(2026, 12, 5)).strftime("%d-%m-%Y")
        if p["doc"] == "cn":
            e = cdnr.setdefault(p["gstin"], dict(ctin=p["gstin"], trdnm=p["name"], supprd=RTNPRD, supfildt=filed, nt=[]))
            e["nt"].append(dict(ntnum=p["no"], ntdt=d, typ="C", val=val, pos=BSTATE, rev="N", itcavl="Y", diffprcnt=1, items=items))
        else:
            e = b2b.setdefault(p["gstin"], dict(ctin=p["gstin"], trdnm=p["name"], supprd=RTNPRD, supfildt=filed, inv=[]))
            inv = dict(inum=p["no"], typ="R", dt=d, val=val, pos=BSTATE, rev="N", itcavl=p.get("itc", "Y"), diffprcnt=1, items=items)
            if p.get("einv"):
                inv.update(srctyp="e-Invoice", irn=hashlib.sha256(p["no"].encode()).hexdigest(), irngendt=d)
            e["inv"].append(inv)
    doc = {"data": {"gstin": W.buyer, "rtnprd": RTNPRD, "version": "1.0", "gendt": "14-12-2026", "docdata": {"b2b": list(b2b.values()), "cdnr": list(cdnr.values())}}}
    (out / "portal" / "gstr2b_112026.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False))


def write_notices_and_imports(W, out, boes):
    n = out / "notices"
    g = W.buyer
    head = f"FORM GST DRC-01C\n[See rule 88D]\nIntimation of difference in input tax credit available in FORM GSTR-2B and that availed in FORM GSTR-3B\n\nTo,\n{BUYER}\nGSTIN: {g}\n\n"
    (n / "1_clean_drc01c.txt").write_text(head + "This intimation is issued on 12/12/2026 under rule 88D. For the month of November 2026 the input tax credit availed in FORM GSTR-3B exceeds the credit available in FORM GSTR-2B. "
                                         "The excess credit availed is ₹ 2,34,567.00. You are advised to pay the excess amount with interest, or reply explaining the reasons, on or before 19/12/2026.\n")
    (n / "2_no_deadline_stated.txt").write_text(head + "This intimation is issued on 12/12/2026. For the month of November 2026 the ITC availed in GSTR-3B exceeds the ITC in GSTR-2B. Excess credit availed: INR 2,34,567. "
                                               "You must respond within the time prescribed.\n")
    (n / "3_scanned_ocr_mangled.txt").write_text("F0RM GST DRC-01C\nIntimation of dlfference in ITC\nTo, Kaveri Hardware & Packaging Pvt Ltd\nIssued on 12-12-2O26 ... for the month of Novemher 2026 the excess credit availed is Rs 2,34,567/-\n"
                                                 "Reply by 19-12-2026 pIease.\n")
    (n / "4_unsupported_show_cause.txt").write_text("FORM GST DRC-01\nSummary of show cause notice\nPeriod of November 2026. Tax demanded Rs. 5,00,000. Dated 12/12/2026. Reply by 12/01/2027.\n")
    (n / "5_amount_conflicts_with_record.txt").write_text(head + "Dated 12/12/2026. For the month of November 2026, excess credit availed is ₹ 9,99,999.00. Reply on or before 19/12/2026.\n")
    (out / "portal" / "import_records.json").write_text(json.dumps({"records": boes}, indent=1))
    (out / "portal" / "import_records_bad.json").write_text(json.dumps({"records": [dict(boe_no="BOE/1111111", icegate_date="2026-11-09", igst="-500.00"), dict(boe_no="///", icegate_date="2026-11-09", igst="10")]}, indent=1))


# ----------------------------------------------------------------------------- photos and Flow prompts

SCEN = {
    "scan": "A flat, evenly lit flatbed-scanner image of the sheet on a plain white background, perfectly straight, sharp, no shadows",
    "desk": "A smartphone photo taken from above at a slight angle of the sheet lying on a worn wooden office desk, warm tungsten lamp light, a slight tilt of about 8 degrees, a pen and a steel paperweight at the edge, mild perspective distortion",
    "crumpled": "A smartphone photo of a badly crumpled and re-flattened sheet, deep creases running through the amount column and the totals, harsh side light casting hard shadows, a corner folded over",
    "blurry": "A hurried handheld smartphone photo in a dim godown, noticeable motion blur, grainy low-light noise, the paper slightly curved, a bit out of focus at one side",
    "whatsapp": "A phone screenshot of a WhatsApp chat on a green-tinted chat background: an incoming forwarded image bubble containing a photo of the invoice, small and slightly compressed, with the label 'Forwarded', the time '11:42 am' and two grey ticks, a text bubble underneath saying 'bhai bill bhej diya check kar lo'",
    "thermal": "A close photo of a narrow thermal-paper receipt held between two fingers, curled and slightly faded grey print, a rubber-stamped GSTIN, shop counter blurred behind",
    "stamp": "A smartphone photo on a desk of the sheet with a round blue company rubber stamp overlapping the invoice number area and a scribbled signature crossing the total, some ink bleed",
    "cropped": "A smartphone photo where the bottom third of the sheet is cut off by the frame edge, so the totals block is not visible, the top and middle are sharp",
    "carbon": "A smartphone photo of a duplicate carbon-copy bill book page with the bound spine on the left, faint blue carbon print, entries filled in by hand with a blue ball pen, a few overwritten digits",
}


def photo_specs(W):
    rng = random.Random(99)
    out = []

    def ps(i):
        return W.psup[i % len(W.psup)]

    def lines(sup, k, rate, lo=1):
        res = []
        for d, hsn, unit, (a, b) in rng.sample(GOODS[sup["goods"]], min(k, 3)):
            q, r = rng.randint(lo, 80), rng.randint(a, b)
            res.append(dict(desc=d, hsn=hsn, unit=unit, qty=q, rate=r, amt=q * r * 100))
        return res

    def mk(pid, i, scen, kind, expect, in2b=True, rate=18, k=2, dayoff=0, **kw):
        sup = ps(i)
        sup["seq"] += rng.randint(2, 9)
        ls = kw.pop("lines", None) or lines(sup, k, rate)
        items = kw.pop("items", None) or [(rate, sum(l["amt"] for l in ls))]
        intra = sup["state"] == BSTATE
        tx = [tax(t, r, intra) for r, t in items]
        d = date(2026, 11, rng.randint(2, 28))
        no = kw.pop("no", None) or numstr(sup["style"], sup["pre"], sup["seq"])
        taxable, ig, cg, sg = sum(t for _, t in items), sum(x[0] for x in tx), sum(x[1] for x in tx), sum(x[2] for x in tx)
        raw = taxable + ig + cg + sg
        out.append(dict(id=pid, supplier=sup, scen=scen, kind=kind, expect=expect, in_2b=in2b, lines=ls, items=items, no=no, date=d, taxable=taxable, igst=ig, cgst=cg, sgst=sg,
                        total=(raw + 50) // 100 * 100, roff=(raw + 50) // 100 * 100 - raw, **kw))

    mk("P01", 0, "scan", "tax_invoice", "clean")
    mk("P02", 1, "desk", "tax_invoice", "clean")
    mk("P03", 2, "crumpled", "tax_invoice", "review: low trust on amounts")
    mk("P04", 3, "blurry", "tax_invoice", "review: unreadable or low trust")
    mk("P05", 4, "whatsapp", "tax_invoice", "clean or review: small text in a screenshot")
    mk("P06", 5, "carbon", "handwritten_cash_memo", "review: handwriting is a stated limit", k=2)
    mk("P07", 10, "thermal", "thermal_receipt", "review likely: faded print", k=1)
    mk("P08", 6, "desk", "page1_of_2", "review: totals are on page 2", k=5, partial="page1")
    p8 = out[-1]
    mk("P09", 6, "desk", "page2_of_2", "review: no invoice lines, only totals", partial="page2", lines=p8["lines"], items=p8["items"], no=p8["no"])
    p9 = out[-1]
    p9.update(date=p8["date"], supplier=p8["supplier"], in_2b=False)  # same invoice as P08: one 2B entry, P09 is its other half
    mk("P10", 7, "desk", "e_invoice_qr", "clean", k=3, rate=18, einv=True)
    mk("P11", 8, "desk", "igst_interstate", "clean", rate=18)
    mk("P12", 9, "desk", "multi_rate", "clean", k=2, items=None)
    p12 = out[-1]
    l = p12["lines"]
    p12["lines"], p12["items"] = l, [(18, l[0]["amt"]), (5, l[1]["amt"])]
    s = p12["supplier"]
    tx = [tax(t, r, s["state"] == BSTATE) for r, t in p12["items"]]
    p12.update(taxable=sum(t for _, t in p12["items"]), igst=sum(x[0] for x in tx), cgst=sum(x[1] for x in tx), sgst=sum(x[2] for x in tx))
    raw = p12["taxable"] + p12["igst"] + p12["cgst"] + p12["sgst"]
    p12["total"], p12["roff"], p12["multirate"] = (raw + 50) // 100 * 100, (raw + 50) // 100 * 100 - raw, True
    mk("P13", 11, "stamp", "tax_invoice", "review: stamp over the number")
    mk("P14", 0, "cropped", "tax_invoice", "review: totals cut off", k=3)
    mk("P15", 1, "desk", "gujarati_bilingual", "clean or review: Gujarati header")
    mk("P16", 2, "desk", "bill_of_supply", "review: no GSTIN, no tax", in2b=False, rate=0, unregistered=True)
    mk("P17", 3, "desk", "credit_note", "review: credit note not netted (OI-009)", no="CN/%d" % (rng.randint(10, 60)), doc="cn")
    mk("P18", 4, "desk", "upi_screenshot", "not an invoice: all fields null", in2b=False, nonInvoice=True)
    mk("P19", 5, "desk", "delivery_challan", "not a tax invoice: no prices", in2b=False, nonInvoice=True)
    mk("P20", 6, "desk", "proforma_invoice", "limit: app has no document-type check, a person must reject it", in2b=False)
    bk = [i for i in W.invs if i["book"] and not i["cases"] and i["sup"]["kind"] == "n"][:1][0]
    out.append(dict(id="P21", supplier=bk["sup"], scen="desk", kind="already_booked_invoice", expect="duplicate of a book row already loaded from the register", in_2b=True, already_booked=bk["id"],
                    lines=[dict(desc="Assorted goods as per order", hsn="7318", unit="Lot", qty=1, rate=bk["taxable"] // 100, amt=bk["taxable"])], items=bk["items"], no=bk["no"], date=bk["date"], taxable=bk["taxable"],
                    igst=bk["igst"], cgst=bk["cgst"], sgst=bk["sgst"], total=bk["total"], roff=0))
    out.append(dict(id="P22", resend="P02", kind="exact_file_sent_twice", expect="409 already loaded (same sha256)"))
    return out


def addr(sup):
    c, pin = CITY[sup["state"]]
    return f"{rng_pick(sup)} {c} {pin}, {PAYLESS[sup['state']]}"


def rng_pick(sup):
    return ("Plot 14, Industrial Estate,", "Shop 3, Market Road,", "Gala 22, Udyog Nagar,", "Survey 81, Highway Side,")[len(sup["name"]) % 4]


def prompt(sp, buyer_gstin):
    sup = sp["supplier"]
    kind = sp["kind"]
    scene = SCEN[sp["scen"]]
    if kind in ("upi_screenshot",):
        return (f"A smartphone screenshot of a fictional UPI payments app called 'PayFast' showing a green tick and 'Payment successful', amount ₹{ind(sp['total'])[:-3]}, "
                f"'Paid to {sup['name']}', 'UPI transaction ID 4026{int(hashlib.sha256(sp['id'].encode()).hexdigest(), 16) % 10**8:08d}', 'Nov 14, 2026, 4:18 pm'. Clean modern UI, no real brand logos. Portrait 9:16.")
    if kind == "delivery_challan":
        return (f"{SCEN['desk']}. The sheet is an Indian DELIVERY CHALLAN from '{sup['name']}', GSTIN {sup['gstin']}, challan no. DC/{sp['no']}, date {sp['date'].strftime('%d-%m-%Y')}, delivered to {BUYER}. "
                f"Table with columns Sr, Description, Qty, Unit and these rows: " + "; ".join(f"{i + 1}. {l['desc']}, {l['qty']} {l['unit']}" for i, l in enumerate(sp["lines"])) +
                ". Footer text: 'Goods sent for job work - not a tax invoice - no value shown'. No prices or tax amounts anywhere. All text sharp and spelled exactly as given.")
    title = {"credit_note": "CREDIT NOTE", "bill_of_supply": "BILL OF SUPPLY", "proforma_invoice": "PROFORMA INVOICE", "handwritten_cash_memo": "CASH / CREDIT MEMO"}.get(kind, "TAX INVOICE")
    rows = "; ".join(f"{i + 1}. {l['desc']}, HSN {l['hsn']}, {l['qty']} {l['unit']}, rate {l['rate']:,}.00, amount {ind(l['amt'])}" + (f", GST {sp['items'][i][0]}%" if sp.get("multirate") else "")
                     for i, l in enumerate(sp["lines"]))
    tot = []
    intra = sup["state"] == BSTATE
    if sp["partial"] == "page1" if "partial" in sp else False:
        scope = "This is PAGE 1 of 2 only. Show the header and the item table, and end with the words 'Continued on next page'. Do not show any taxable value, tax or total anywhere on this page."
    elif sp.get("partial") == "page2":
        scope = "This is PAGE 2 of 2 only. Show 'Page 2 of 2', no item table, and only the totals block."
    else:
        scope = ""
    if kind != "bill_of_supply":
        for rt, tx in sp["items"]:
            a, c, s = tax(tx, rt, intra)
            tot.append(f"'IGST @{rt}% {ind(a)}'" if a else f"'CGST @{rt / 2:g}% {ind(c)}', 'SGST @{rt / 2:g}% {ind(s)}'")
    ro = f"'Round off {'+' if sp['roff'] >= 0 else '-'}{abs(sp['roff']) // 100}.{abs(sp['roff']) % 100:02d}', " if sp["roff"] else ""
    tail = (f"Totals block: 'Taxable value {ind(sp['taxable'])}', " + ", ".join(tot) + f", {ro}'Grand total ₹ {ind(sp['total'])}', 'Amount in words: {words(sp['total'] // 100)}'." if kind != "bill_of_supply" else
            f"Totals block: 'Total ₹ {ind(sp['total'])}', and the line 'Composition dealer - not eligible to collect tax' with no GSTIN printed for the supplier.")
    extra = ""
    if sp.get("einv"):
        extra = " Include a printed QR code at the top right and the lines 'IRN: 9f1c...e4a2 (64 hex characters)', 'Ack No: 112610004455', 'Ack Date: " + sp["date"].strftime("%d-%m-%Y") + "'."
    if kind == "gujarati_bilingual":
        extra = " The shop name is also printed in Gujarati script above the English name, and the column headings are bilingual Gujarati and English."
    if kind == "handwritten_cash_memo":
        extra = " Printed form with handwritten entries in blue ink: the invoice number, date, items, amounts and total are handwritten; the supplier name and GSTIN are rubber-stamped."
    if kind == "credit_note":
        extra = " Add the line 'Against invoice no. INV-1042 dated 02-11-2026' and the reason 'Goods returned - damaged'."
    if kind == "proforma_invoice":
        extra = " Add the line 'Not a tax invoice - for advance payment only'."
    if kind == "thermal_receipt":
        extra = " Single-column narrow receipt layout instead of a table."
    gs = "" if kind == "bill_of_supply" else f", GSTIN: {sup['gstin']}"
    if sp.get("partial") == "page2":
        return (f"{scene}. The sheet is the SECOND and last page of an Indian TAX INVOICE, portrait. At the very top, small text: 'Invoice No: {sp['no']} (continued)' and 'Page 2 of 2'. "
                f"There is no item table and no supplier address block on this page, only the totals block: 'Taxable value {ind(sp['taxable'])}', " + ", ".join(tot) +
                f", {ro}'Grand total ₹ {ind(sp['total'])}', 'Amount in words: {words(sp['total'] // 100)}'. Footer: 'For {sup['name']}' with a signature scrawl and 'Authorised Signatory'. "
                "Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.")
    return (f"{scene}. The document is an Indian {title}{'' if kind == 'thermal_receipt' else ', portrait A4'}, printed in black with simple lines. Header: '{sup['name']}', address '{addr(sup)}'{gs}. "
            f"Right side: 'Invoice No: {sp['no']}' and 'Date: {sp['date'].strftime('%d-%m-%Y')}'. 'Bill to: {BUYER}, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: {buyer_gstin}'. "
            f"{'' if kind == 'thermal_receipt' else 'Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: '}{rows}. {scope} {tail if not scope or scope.endswith('only the totals block.') else ''} "
            f"Footer: 'For {sup['name']}' with a signature scrawl and 'Authorised Signatory'.{extra} "
            f"Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.").replace("  ", " ")


def write_photos(W, out):
    specs = photo_specs(W)
    cases, portal_rows = [], []
    md = ["# Flow prompts: invoices that arrive on WhatsApp", "",
          "Generated from `invoices/cases.json`, so every number in a prompt is the number the app is scored against.", "",
          "**How to use**", "1. In Flow open a new project, choose *Create Image*, aspect ratio 3:4 (9:16 for P05, P18), 4 outputs per prompt.",
          "2. Paste one prompt, pick the output you want, download it as PNG, and save it as `testdata/invoices/img/<id>.png` (for example `P02.png`).",
          "3. **Open every image and check the digits.** Image models drop and swap characters, and that is itself a useful test, but the truth file says what you *asked* for. "
          "Where the picture shows something else, edit that case in `cases.json` to what is printed before you score, or keep it as a deliberate misread.",
          "4. Run `python3 testdata/e2e.py --photos` (needs a vision model slot set up for the tenant, see README).", "",
          "Order: P01 to P05 are the everyday cases, P06 to P15 are hostile layouts, P16 to P22 test what the app should refuse.", ""]
    for sp in specs:
        if "resend" in sp:
            cases.append(dict(id=sp["id"], file=f"invoices/img/{sp['id']}.png", resend=sp["resend"], expect=sp["expect"]))
            md += [f"## {sp['id']} · {sp['kind']}", "", f"No prompt: upload `P02.png` a second time. Expect: {sp['expect']}.", ""]
            continue
        sup = sp["supplier"]
        full = sp["kind"] not in ("upi_screenshot", "delivery_challan")
        c = dict(id=sp["id"], file=f"invoices/img/{sp['id']}.png", kind=sp["kind"], scenario=sp["scen"], expect=sp["expect"], in_2b=sp["in_2b"],
                 fields=dict(supplier_name=sup["name"], supplier_gstin="" if sp.get("unregistered") else sup["gstin"], invoice_no=sp["no"], invoice_date=sp["date"].strftime("%d-%m-%Y"),
                             taxable=plain(sp["taxable"]), igst=plain(sp["igst"]), cgst=plain(sp["cgst"]), sgst=plain(sp["sgst"]), total=plain(sp["total"])) if full else None)
        if sp.get("partial") == "page1":
            c["fields"].update(taxable="", igst="", cgst="", sgst="", total="")
        if sp.get("partial") == "page2":
            c["fields"].update(supplier_gstin="", invoice_date="")
        if sp["scen"] == "cropped":
            c["fields"].update(taxable="", igst="", cgst="", sgst="", total="")
        if sp.get("already_booked"):
            c["already_booked"] = sp["already_booked"]
        cases.append(c)
        if sp["in_2b"] and sp.get("kind") not in ("proforma_invoice",) and not sp.get("already_booked"):
            doc = "cn" if sp.get("doc") == "cn" else "inv"
            portal_rows.append(dict(gstin=sup["gstin"], name=sup["name"].upper(), no=sp["no"], date=sp["date"], filed=date(2026, 12, 6), itc="Y", doc=doc,
                                    items=[(rt, tx) + tax(tx, rt, sup["state"] == BSTATE) for rt, tx in sp["items"]], einv=bool(sp.get("einv"))))
        md += [f"## {sp['id']} · {sp['kind']} · {sp['scen']}", "", f"Expect: **{sp['expect']}**. In 2B: {'yes' if sp['in_2b'] else 'no'}.", "", "```text", prompt(sp, W.buyer), "```", ""]
    (out / "invoices" / "img").mkdir(parents=True, exist_ok=True)
    (out / "invoices" / "cases.json").write_text(json.dumps(cases, indent=1, ensure_ascii=False))
    (out / "invoices" / "FLOW_PROMPTS.md").write_text("\n".join(md))
    return portal_rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args()
    for d in ("books", "portal", "notices", "invoices"):
        (HERE / d).mkdir(exist_ok=True)
    W, boes = build(a.seed)
    truth = write_books(W, HERE)
    write_rejects(HERE)
    photo_rows = write_photos(W, HERE)
    write_portal(W, HERE, photo_rows)
    write_notices_and_imports(W, HERE, boes)
    dbg = lambda i: (i["fix"] or {}).get("supplier_gstin") or re.sub(r"[\s\u200b]", "", i["book"]["gstin"]).upper() if i["book"] else ""
    inv = {i["id"]: dict(gstin=i["sup"]["gstin"], db_gstin=dbg(i), book_no=i["book"]["no"] if i["book"] else None, portal_no=i["portal"]["no"] if i["portal"] else None, cases=i["cases"],
                         in_books=bool(i["book"]), in_portal=bool(i["portal"]), ledger=i["ledger"]) for i in W.invs}
    (HERE / "truth.json").write_text(json.dumps(dict(buyer_gstin=W.buyer, period=PERIOD, files=truth, invoices=inv, imports=boes), indent=1, ensure_ascii=False))
    print(f"{len(W.invs)} invoices, buyer {W.buyer}")


if __name__ == "__main__":
    main()
