"""Full synthetic world: three fictional tenants, six months each, all 28 cause classes planted with a documented signature.

Everything is seeded and byte-reproducible. Facts that look like law (which ledgers are blocked, how old is "old", the amount
that makes a bill large) are invented test values for this fictional world, not statements of current GST law. GSTR-2B key
names are approximated from memory, as in generate.py, and have not been checked against a downloaded file.
"""
import argparse
import csv
import hashlib
import json
import random
import re
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from ..gstin import make_gstin, valid
from ..match.exact import Rec
from .generate import FIRST, KIND, KIND_STYLES, KINDS, LEDGERS, LETTERS, RATES, STATES, base_number, fdate, money, swap_digits, tax, variant

BUYER_STATE = "27"
MONTHS = (6, 7, 8, 9, 10, 11)
SPLITS = {"train": (101, 102, 103), "calibration": (151, 152), "heldout": (201, 202, 203)}
SCALE = {"profile": "trader", "seed": 901, "n": 30000, "months": 1}
BLOCKED_LEDGERS = ("Motor vehicle repairs", "Staff food and beverages", "Club membership")
MIXED_LEDGER = "Common inputs (taxable and exempt use)"
LARGE_RUPEES = 600000  # invented size at which the fictional world expects an e-invoice

# Share of each month's invoices carrying each cause. Profiles scale some of them.
SHARES = {
    "SUP_LATE_FILING": .030, "SUP_QRMP_NO_IFF": .006, "SUP_CANCELLED": .004, "SUP_B2C_MISREPORT": .004, "SUP_TAX_UNPAID": .005, "SUP_NO_IRN": .005,
    "INV_WRONG_GSTIN": .006, "INV_NUMBER_FORMAT": .040, "INV_DUPLICATE": .005, "INV_VALUE_DIFF": .025,
    "BUY_MANUAL_ENTRY": .008, "BUY_PARTIAL_INVNO": .005, "BUY_LATE_BOOKING": .006, "BUY_PAYDATE_AS_INVDATE": .005, "BUY_BULK_JOURNAL": .004,
    "TIM_MONTH_END_NEXT": .006, "TIM_ICEGATE_DATE": .004, "TIM_16_4_LAPSED": .004, "TIM_PERIOD_MISMATCH": .006,
    "ELG_BLOCKED_17_5": .008, "ELG_MIXED_USE": .006, "ELG_180_DAY": .005, "ELG_RCM": .008, "ELG_IMPORT": .006, "ELG_ISD_BRANCH": .004, "ELG_ECOM_NO_GSTIN": .004,
    "PRT_IMS_DEEMED_ACCEPT": .008, "PRT_CREDIT_NOTE_FORCED": .004,
}
PROFILES = {
    "trader": {"INV_NUMBER_FORMAT": 2, "BUY_MANUAL_ENTRY": 2, "BUY_PARTIAL_INVNO": 2},
    "manufacturer": {"ELG_IMPORT": 4, "ELG_RCM": 3, "ELG_MIXED_USE": 3, "ELG_BLOCKED_17_5": 2, "TIM_ICEGATE_DATE": 4},
    "services": {"ELG_ISD_BRANCH": 6, "ELG_ECOM_NO_GSTIN": 6, "ELG_RCM": 2, "PRT_CREDIT_NOTE_FORCED": 3},
}
ACTIONS = {"MATCHED_OK": "claim", "SUP_LATE_FILING": "chase_supplier_and_defer_claim", "INV_NUMBER_FORMAT": "confirm_match_after_normalisation",
           "INV_VALUE_DIFF": "verify_invoice_then_request_amendment_or_fix_books"}


def period(mo: int) -> str:
    return f"2026-{mo:02d}"


def nextmonth(mo: int, day: int) -> date:
    return date(2026 + mo // 12, mo % 12 + 1, day)


def age_days(book_row: dict) -> int:
    """Days from the invoice date to the 28th of the book period; a fixed reference so the figure is reproducible."""
    y, m = int(book_row["period"][:4]), int(book_row["period"][5:])
    d = book_row["invoice_date"]
    return (date(y, m, 28) - date(int(d[-4:]), int(d[3:5]), int(d[:2]))).days


class Ctx:
    def __init__(self, profile, seed):
        self.profile, self.rng = profile, random.Random(f"{profile}:{seed}")
        rng = self.rng
        pan = lambda: "".join(rng.choice(LETTERS) for _ in range(5)) + f"{rng.randint(0, 9999):04d}" + rng.choice(LETTERS)
        p = pan()
        self.buyer, self.branch = make_gstin(BUYER_STATE, p), make_gstin("29", p)
        names = [f"{a} {b}" for a in FIRST for b in KIND]
        rng.shuffle(names)
        self.suppliers = []
        for i in range(70):
            st = rng.choice(STATES)
            self.suppliers.append(dict(
                name=names[i], gstin=make_gstin(st, pan()), state=st, style=i % 4, prefix="".join(rng.choice(LETTERS) for _ in range(3)),
                seq=rng.randint(1, 300), filing_day=rng.randint(1, 11), cancelled=i < 5, quarterly=5 <= i < 13, einvoice=13 <= i < 40))
        self.late_on: dict = {}
        self.b2c: dict = defaultdict(int)
        self.seq = 0

    def pool(self, mo):
        # A supplier that filed late this month has none of its invoices on the portal, so it is left out of every other record.
        return [s for s in self.suppliers if not s["cancelled"] and (not s["quarterly"] or mo % 3 == 0) and (s["gstin"], mo) not in self.late_on]

    def pick(self, mo, **want):
        pool = [s for s in self.suppliers if all(s[k] == v for k, v in want.items())] if want else self.pool(mo)
        return self.rng.choice(pool)


def record(ctx: Ctx, mo: int, day=None, supplier=None, rupees=None) -> dict:
    rng = ctx.rng
    s = supplier or ctx.pick(mo)
    s["seq"] += rng.randint(1, 3)
    d = date(2026, mo, day or rng.randint(1, 28))
    rupees = rupees or max(500, round(rng.lognormvariate(9.5, 1.0)))
    taxable = rupees * 100 + rng.choice((0, 0, 0, 25, 50, 75))
    no = base_number(s["style"], s["prefix"], s["seq"])
    paid = None if rng.random() < .1 else d + timedelta(days=rng.randint(5, 40))
    return dict(
        s=s, d=d, taxable=taxable, rate=rng.choice(RATES), intra=s["state"] == BUYER_STATE, bk=no, pt=no, bg=s["gstin"], pg=s["gstin"],
        bper=mo, pper=mo, bdate=d, pdate=d, ptaxable=taxable, kind="invoice", dtype="invoice", ledger=rng.choice([x for x in LEDGERS]),
        booked=d, pay=paid, irn="IRN" + hashlib.sha1(no.encode()).hexdigest()[:10] if s["einvoice"] else "", recipient=ctx.buyer,
        itcavl="Y", rsn="", ims=None, cause="MATCHED_OK", detail={}, narr="", dup=False, side="both")


def typo(rng, text):
    digits = [i for i, c in enumerate(text) if c.isdigit()]
    i = rng.choice(digits)
    return text[:i] + rng.choice([c for c in "0123456789" if c != text[i]]) + text[i + 1:]


OWN = {"SUP_LATE_FILING", "SUP_QRMP_NO_IFF", "SUP_CANCELLED", "SUP_NO_IRN", "INV_NUMBER_FORMAT", "TIM_MONTH_END_NEXT", "TIM_ICEGATE_DATE",
       "TIM_PERIOD_MISMATCH", "ELG_180_DAY", "BUY_BULK_JOURNAL"}


def plant(ctx: Ctx, cause: str, mo: int, k: int) -> list[dict]:
    """Returns the records one planted cause produces (one, or several for bulk journals)."""
    rng = ctx.rng
    r = None if cause in OWN else record(ctx, mo)
    if cause == "SUP_LATE_FILING":
        late = sorted(g for g, m in ctx.late_on if m == mo)
        if len(late) >= 12:
            chosen = rng.choice(late)
            pick = next(x for x in ctx.suppliers if x["gstin"] == chosen)
        else:
            pick = rng.choice([x for x in ctx.pool(mo) if not x["quarterly"]])
        r = record(ctx, mo, supplier=pick)
        ctx.late_on.setdefault((r["s"]["gstin"], mo), nextmonth(mo, rng.randint(15, 25)))
        r["pper"] = None
    elif cause == "SUP_QRMP_NO_IFF":
        r = record(ctx, mo, supplier=ctx.pick(mo, quarterly=True))
        r["pper"] = None
    elif cause == "SUP_CANCELLED":
        r = record(ctx, mo, supplier=ctx.pick(mo, cancelled=True))
        r["pper"] = None
    elif cause == "SUP_B2C_MISREPORT":
        r["pper"] = None
        ctx.b2c[(r["s"]["gstin"], mo)] += r["taxable"] + sum(tax(r["taxable"], r["rate"], r["intra"]))
    elif cause == "SUP_TAX_UNPAID":
        r["itcavl"], r["rsn"] = "N", "tax_not_paid"
    elif cause == "SUP_NO_IRN":
        r = record(ctx, mo, supplier=ctx.pick(mo, einvoice=True), rupees=rng.randint(LARGE_RUPEES, 2 * LARGE_RUPEES))
        r["pper"], r["irn"] = None, ""
    elif cause == "INV_WRONG_GSTIN":
        g = r["bg"]
        while g == r["bg"] or valid(g):
            i = rng.randrange(2, 14)
            g = r["bg"][:i] + rng.choice("0123456789ABCDEFGH") + r["bg"][i + 1:]
        r["bg"] = g
    elif cause == "INV_NUMBER_FORMAT":
        kind = KINDS[k % len(KINDS)]
        r = record(ctx, mo, supplier=rng.choice([x for x in ctx.pool(mo) if x["style"] in KIND_STYLES[kind]]))
        side = "books" if rng.random() < .7 else "portal"
        r["bk" if side == "books" else "pt"] = variant(kind, r["s"]["style"], r["s"]["prefix"], r["s"]["seq"])
        r["detail"] = {"variant": kind, "side": side}
    elif cause == "INV_DUPLICATE":
        r["dup"] = True
    elif cause == "INV_VALUE_DIFF":
        kind = ("rounding", "percent", "transposition")[k % 3]
        t = r["taxable"]
        r["ptaxable"] = (t + rng.randint(1, 9) * 100 if kind == "rounding" else t * (100 + rng.choice((-5, -3, -2, 2, 3, 5))) // 100
                         if kind == "percent" else swap_digits(rng, t // 100) * 100 + t % 100)
        r["detail"] = {"kind": kind}
    elif cause == "BUY_MANUAL_ENTRY":
        r["bk"], r["narr"] = typo(rng, r["pt"]), "Keyed by hand"
    elif cause == "BUY_PARTIAL_INVNO":
        r["bk"] = re.search(r"\d+$", r["pt"]).group()
    elif cause == "BUY_LATE_BOOKING":
        r["bper"], r["booked"] = mo + 1, nextmonth(mo, rng.randint(1, 20))
    elif cause == "BUY_PAYDATE_AS_INVDATE":
        r["bdate"] = r["pay"] = r["booked"] = nextmonth(mo, rng.randint(5, 20))
        r["bper"] = mo + 1
    elif cause == "BUY_BULK_JOURNAL":
        s = ctx.pick(mo)
        parts = [record(ctx, mo, supplier=s) | {"cause": cause, "bper": None, "side": "portal"} for _ in range(3)]
        ctx.seq += 1
        r = record(ctx, mo, supplier=s) | {"cause": cause, "pper": None, "bk": f"BULK/{s['prefix']}/{ctx.seq}", "taxable": sum(p["taxable"] for p in parts),
                                           "rate": parts[0]["rate"], "intra": parts[0]["intra"], "pay": None, "detail": {"parts": len(parts)},
                                           "narr": "Journal entry for the month's supplier invoices"}
        r["bsum"] = [sum(x) for x in zip(*(tax(p["taxable"], p["rate"], p["intra"]) for p in parts))]
        return [r, *parts]
    elif cause == "TIM_MONTH_END_NEXT":
        r = record(ctx, mo, day=rng.choice((29, 30)))
        r["pper"] = mo + 1
    elif cause == "TIM_ICEGATE_DATE":
        no = f"BOE/{rng.randint(1000000, 9999999)}"
        r = record(ctx, mo, day=rng.choice((28, 29, 30)))
        r.update(kind="import", bg="", pg="", bk=no, pt=no, ledger="Imported raw materials", pdate=nextmonth(mo, rng.randint(1, 5)), pper=mo + 1)
    elif cause == "TIM_16_4_LAPSED":
        r["d"] = r["bdate"] = r["pdate"] = r["d"] - timedelta(days=rng.randint(450, 540))
        r["pper"] = None
    elif cause == "TIM_PERIOD_MISMATCH":
        r = record(ctx, mo, day=rng.randint(5, 20))
        r["pper"] = mo + 1
    elif cause == "ELG_BLOCKED_17_5":
        r["ledger"] = rng.choice(BLOCKED_LEDGERS)
    elif cause == "ELG_MIXED_USE":
        r["ledger"] = MIXED_LEDGER
    elif cause == "ELG_180_DAY":
        r = record(ctx, mo)
        r["d"] = r["bdate"] = r["pdate"] = r["d"] - timedelta(days=rng.randint(190, 230))
        r["pay"] = None
    elif cause == "ELG_RCM":
        r.update(kind="rcm", bg="UNREGISTERED", pper=None, ledger=rng.choice(("Freight (GTA)", "Legal fees")),
                 narr="Reverse charge purchase from an unregistered supplier")
    elif cause == "ELG_IMPORT":
        no = f"BOE/{rng.randint(1000000, 9999999)}"
        r.update(kind="import", bg="", pg="", bk=no, pt=no, pper=None, ledger="Imported raw materials", narr="Bill of entry")
    elif cause == "ELG_ISD_BRANCH":
        r["recipient"], r["pper"] = ctx.branch, None
    elif cause == "ELG_ECOM_NO_GSTIN":
        no = f"ORD-{rng.randint(100, 999)}-{rng.randint(1000, 9999)}"
        r.update(kind="marketplace", bg="", pg="", bk=no, pt=no, pper=None, ledger="Marketplace purchases", narr="Marketplace order, seller GSTIN not on invoice")
    elif cause == "PRT_IMS_DEEMED_ACCEPT":
        r["ims"] = "pending"
    elif cause == "PRT_CREDIT_NOTE_FORCED":
        r.update(bper=None, dtype="credit_note", bk=None, pt=f"CN-{r['s']['seq']}", side="portal")
    r["cause"] = cause
    return [r]


def counts(profile: str, mo: int, n: int) -> dict:
    mult = PROFILES[profile]
    out = {c: max(1, round(n * sh * mult.get(c, 1))) for c, sh in SHARES.items()}
    if mo % 3 == 0:
        out["SUP_QRMP_NO_IFF"] = 0  # quarter-end months: a quarterly filer reports everything, so no missing-IFF case
    if mo == MONTHS[-1]:
        for c in ("BUY_LATE_BOOKING", "BUY_PAYDATE_AS_INVDATE"):
            out[c] = 0  # these need the next month's register
    return out


def build_tenant(profile: str, seed: int, n: int = 800, months: int = 6) -> dict:
    ctx = Ctx(profile, seed)
    mos = MONTHS[:months]
    recs: list[dict] = []
    for mo in mos:
        mix = counts(profile, mo, n)
        planted = 0
        for cause, c in mix.items():
            for k in range(c):
                made = plant(ctx, cause, mo, k + mo)
                recs += made
                planted += sum(1 for r in made if r["bper"] is not None)
        recs += [record(ctx, mo) for _ in range(max(0, n - planted))]
    taken = {(r["pg"], r["pt"]) for r in recs if r["pper"] is not None}
    for r in recs:
        while r["cause"] == "BUY_MANUAL_ENTRY" and (r["bg"], r["bk"]) in taken:
            r["bk"] = typo(ctx.rng, r["pt"])
    for r in recs:
        if r["cause"] == "MATCHED_OK" and r["bper"] is not None and ctx.rng.random() < .05:
            r["ims"] = "accepted"

    books = sorted((r for r in recs if r["bper"] is not None), key=lambda r: (r["bper"], r["bdate"], r["s"]["name"], r["bk"]))
    register, truth, ims, rowof = [], [], [], {}
    for row, r in enumerate(books, 1):
        igst, cgst, sgst = r["bsum"] if "bsum" in r else tax(r["taxable"], r["rate"], r["intra"])
        base = dict(
            row=row, period=period(r["bper"]), supplier_name=r["s"]["name"], supplier_gstin=r["bg"], recipient_gstin=r["recipient"], invoice_no=r["bk"],
            invoice_date=fdate(r["bdate"]), booking_date=fdate(r["booked"]), taxable=money(r["taxable"]), igst=money(igst), cgst=money(cgst), sgst=money(sgst),
            total=money(r["taxable"] + igst + cgst + sgst), ledger=r["ledger"], narration=r["narr"] or f"{r['ledger']} purchase",
            payment_date=fdate(r["pay"]) if r["pay"] else "", irn=r["irn"], kind=r["kind"])
        for copy in range(2 if r["dup"] else 1):
            register.append({**base, "row": len(register) + 1})
            rowof.setdefault(id(r), []).append(len(register))
    portal, pid = [], 0
    for r in sorted((r for r in recs if r["pper"] is not None), key=lambda r: (r["pper"], r["pdate"], r["s"]["name"], r["pt"])):
        igst, cgst, sgst = tax(r["ptaxable"], r["rate"], r["intra"])
        pid += 1
        portal.append(dict(id=pid, period=period(r["pper"]), ctin=r["pg"], trdnm=r["s"]["name"], inum=r["pt"], dt=fdate(r["pdate"]), typ="C" if r["dtype"] == "credit_note" else "R",
                           kind=r["kind"], taxable=money(r["ptaxable"]), igst=money(igst), cgst=money(cgst), sgst=money(sgst), rate=r["rate"],
                           itcavl=r["itcavl"], rsn=r["rsn"], supfildt=fdate(nextmonth(r["pper"], r["s"]["filing_day"]))))
        r["pid"] = pid
        if r["ims"]:
            ims.append(dict(ctin=r["pg"], inum=r["pt"], period=period(r["pper"]), action=r["ims"], past_cutoff=r["ims"] == "pending"))
    for r in recs:
        key = {"ctin": r["pg"], "inum": r["pt"], "period": period(r["pper"]), "doc_type": r["dtype"]} if r["pper"] is not None else None
        for row in rowof.get(id(r), [None] if r["side"] == "portal" else []):
            truth.append(dict(book_row=row, period=period(r["bper"]) if row else None, portal_key=key, portal_id=r.get("pid"),
                              primary_cause=r["cause"], secondary_causes=[], correct_action=ACTIONS.get(r["cause"], "review"), detail=r["detail"]))
    truth.sort(key=lambda t: (t["book_row"] is None, t["book_row"] or t["portal_id"]))

    master = [dict(gstin=s["gstin"], name=s["name"], state=s["state"], status="cancelled" if s["cancelled"] else "active",
                   cancel_date=fdate(date(2026, 5, 1)) if s["cancelled"] else "", frequency="quarterly" if s["quarterly"] else "monthly",
                   einvoice_mandated=s["einvoice"]) for s in ctx.suppliers]
    filings = []
    for s in ctx.suppliers:
        for mo in mos:
            late = ctx.late_on.get((s["gstin"], mo))
            filings.append(dict(gstin=s["gstin"], period=period(mo), filed_on=fdate(late or nextmonth(mo, s["filing_day"])), late=late is not None,
                                b2c_value=money(ctx.b2c[(s["gstin"], mo)])))
    return dict(profile=profile, seed=seed, buyer_gstin=ctx.buyer, branch_gstin=ctx.branch, periods=[period(m) for m in mos],
                register=register, portal=portal, supplier_master=master, supplier_filings=filings, ims=ims, truth=truth)


def to_recs(world: dict):
    """The same books and portal records as the matcher sees them, built in memory."""
    day = lambda s: date(int(s[-4:]), int(s[3:5]), int(s[:2]))
    books = [Rec(r["row"], "book", r["period"], "invoice", r["supplier_gstin"], r["invoice_no"], day(r["invoice_date"]), Decimal(r["taxable"]),
                 Decimal(r["igst"]), Decimal(r["cgst"]), Decimal(r["sgst"])) for r in world["register"]]
    portal = [Rec(p["id"], "portal", p["period"], "credit_note" if p["typ"] == "C" else "invoice", p["ctin"], p["inum"], day(p["dt"]),
                  Decimal(p["taxable"]), Decimal(p["igst"]), Decimal(p["cgst"]), Decimal(p["sgst"])) for p in world["portal"]]
    return books, portal


def _csv(path: Path, rows: list, names=None):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=names or list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def write_tenant(world: dict, out) -> None:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    _csv(out / "purchase_register.csv", world["register"])
    _csv(out / "supplier_master.csv", world["supplier_master"])
    _csv(out / "supplier_filings.csv", world["supplier_filings"])
    _csv(out / "ims.csv", world["ims"] or [dict(ctin="", inum="", period="", action="", past_cutoff="")])
    for per in world["periods"] + [period(int(world["periods"][-1][5:]) + 1)]:
        b2b, impg, cdnr = {}, [], {}
        for p in (p for p in world["portal"] if p["period"] == per):
            it = [dict(num=1, rt=p["rate"], txval=p["taxable"], igst=p["igst"], cgst=p["cgst"], sgst=p["sgst"], cess=0)]
            inv = dict(inum=p["inum"], typ=p["typ"], dt=p["dt"], itcavl=p["itcavl"], rsn=p["rsn"], items=it)
            if p["kind"] == "import":
                impg.append(dict(boenum=p["inum"], boedt=p["dt"], items=it))
            elif p["typ"] == "C":
                cdnr.setdefault(p["ctin"], dict(ctin=p["ctin"], trdnm=p["trdnm"], nt=[]))["nt"].append(dict(ntnum=p["inum"], ntdt=p["dt"], typ="C", items=it))
            else:
                b2b.setdefault(p["ctin"], dict(ctin=p["ctin"], trdnm=p["trdnm"], supprd=per, supfildt=p["supfildt"], inv=[]))["inv"].append(inv)
        doc = {"data": {"gstin": world["buyer_gstin"], "rtnprd": per, "docdata": {"b2b": list(b2b.values()), "impg": impg, "cdnr": list(cdnr.values())}}}
        (out / f"gstr2b_{per}.json").write_text(json.dumps(doc, sort_keys=True, indent=1) + "\n")
    (out / "truth.json").write_text(json.dumps(world["truth"], sort_keys=True, indent=1) + "\n")


def sample_markdown(worlds: dict) -> str:
    """A review sheet for the owner: the taxonomy and two generated examples per class. Read before scoring anything against it."""
    from ..taxonomy import CLASSES
    lines = ["# World review sample", "", "Synthetic data. Please check each class description and each example before anything is scored against this world.",
             "Mark anything that looks wrong or unrealistic; that is the point of this sheet.", ""]
    w = worlds["trader"]
    books = {r["row"]: r for r in w["register"]}
    for cause, text in CLASSES.items():
        lines += [f"## {cause}", "", text, ""]
        shown = [t for t in w["truth"] if t["primary_cause"] == cause][:2]
        for t in shown:
            b = books.get(t["book_row"])
            lines.append(f"- Books: {b['invoice_no']} dated {b['invoice_date']}, taxable {b['taxable']}, ledger {b['ledger']}, narration “{b['narration']}”" if b
                         else f"- Portal-only record: {t['portal_key']}")
            if t["portal_key"]:
                lines.append(f"  - Portal: {t['portal_key']['inum']} in period {t['portal_key']['period']}")
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=list(PROFILES))
    ap.add_argument("--seed", type=int, default=101)
    ap.add_argument("--n", type=int, default=800)
    ap.add_argument("--months", type=int, default=6)
    ap.add_argument("--out")
    ap.add_argument("--sample", help="write the owner review sheet to this file")
    a = ap.parse_args()
    if a.sample:
        Path(a.sample).write_text(sample_markdown({p: build_tenant(p, a.seed, a.n) for p in PROFILES}) + "\n")
    if a.out:
        write_tenant(build_tenant(a.profile or "trader", a.seed, a.n, a.months), a.out)
