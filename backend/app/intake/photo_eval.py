"""Field accuracy and the review curve for the photo route, on a SIMULATED reader.

No image is rendered and no model is called. Invoices are made up with known values; two stand-in readers corrupt them in the ways bills get misread
(a digit confused, a character dropped, two digits swapped). One stands in for classic OCR plus regex (noisier, no confidence), one for a vision model
(less noisy, with a confidence that is often too high). This measures what the checks and the review routing add, not how well any real model reads."""
import random
from decimal import Decimal

from ..gstin import make_gstin
from . import vision
from .normalise import parse_date

CONFUSE = {"0": "8", "1": "7", "5": "6", "8": "3", "2": "7", "6": "5", "3": "8", "7": "1", "9": "4", "4": "9"}


def corrupt(rng: random.Random, v: str) -> str:
    idx = [i for i, ch in enumerate(v) if ch.isalnum()]
    if not idx:
        return v
    i = rng.choice(idx)
    kind = rng.choice(("sub", "drop", "swap"))
    if kind == "drop" and len(v) > 3:
        return v[:i] + v[i + 1:]
    if kind == "swap" and i + 1 < len(v) and v[i] != v[i + 1]:
        return v[:i] + v[i + 1] + v[i] + v[i + 2:]
    ch = v[i]
    return v[:i] + CONFUSE[ch] + v[i + 1:] if ch in CONFUSE else v[:i] + v[i + 1:]


def invoice(rng: random.Random, i: int) -> dict:
    taxable = rng.randint(1000, 90000)
    half = round(taxable * 0.09, 2)
    t = {"supplier_name": rng.choice(["Shree Traders", "Om Logistics", "Kaveri Steel", "Patel & Sons"]) + f" {i}",
         "supplier_gstin": make_gstin(rng.choice(["27", "29", "24"]), "".join(rng.choice("ABCDEFGHJK") for _ in range(5)) + f"{rng.randint(0, 9999):04d}" + "A"),
         "invoice_no": f"INV/{rng.randint(10, 99)}/{rng.randint(1000, 9999)}", "invoice_date": f"{rng.randint(1, 28):02d}-11-2026",
         "taxable": f"{taxable:.2f}", "igst": "0.00", "cgst": f"{half:.2f}", "sgst": f"{half:.2f}"}
    t["total"] = f"{Decimal(t['taxable']) + Decimal(t['cgst']) + Decimal(t['sgst']):.2f}"
    return t


def read(rng, real: dict, p_err: float, overconfident: float | None) -> dict:
    out = {}
    for f in vision.FIELDS:
        wrong = rng.random() < p_err
        v = corrupt(rng, real[f]) if wrong else real[f]
        if overconfident is None:
            conf = 0.9  # classic OCR gives no usable confidence
        elif wrong:
            conf = rng.uniform(0.85, 0.99) if rng.random() < overconfident else rng.uniform(0.3, 0.84)
        else:
            conf = rng.uniform(0.88, 0.995) if rng.random() < 0.93 else rng.uniform(0.5, 0.87)
        out[f] = {"value": v, "confidence": conf, "page": 1, "bbox": None}
    return out


def _same(f, a, b):
    return a == b


def run(n: int = 400, seed: int = 7) -> dict:
    rng = random.Random(seed)
    reals = [invoice(rng, i) for i in range(n)]
    ocr = [read(rng, t, 0.12, None) for t in reals]
    vis = [read(rng, t, 0.05, 0.4) for t in reals]
    acc = {"classic OCR plus regex": {}, "vision alone": {}, "vision with checks and review": {}}
    wrong_all, scored = [], []  # per field: (wrong?, trust with checks, confidence alone)
    for f in vision.FIELDS:
        acc["classic OCR plus regex"][f] = sum(o[f]["value"] == t[f] for o, t in zip(ocr, reals)) / n
        acc["vision alone"][f] = sum(v[f]["value"] == t[f] for v, t in zip(vis, reals)) / n
    kept = {f: [0, 0] for f in vision.FIELDS}  # right among fields that were not sent to review
    reviewed = 0
    for v, t in zip(vis, reals):
        bad = vision.validate(v)
        tr = vision.trust(v, bad)
        for f in vision.FIELDS:
            wrong = v[f]["value"] != t[f]
            scored.append((wrong, tr[f], v[f]["confidence"]))
            if tr[f] >= vision.REVIEW_BELOW:
                kept[f][0] += 1
                kept[f][1] += not wrong
            else:
                reviewed += 1
    for f in vision.FIELDS:
        acc["vision with checks and review"][f] = kept[f][1] / kept[f][0] if kept[f][0] else None
    total_wrong = sum(w for w, _, _ in scored)

    def curve(idx):
        order = sorted(scored, key=lambda s: s[idx])
        rows = []
        for pct in (0, 5, 10, 15, 20, 30, 50):
            k = int(len(order) * pct / 100)
            missed = sum(w for w, _, _ in order[k:])
            rows.append({"review_rate": pct / 100, "missed_error_rate": round(missed / total_wrong, 4)})
        return rows

    return {"synthetic": True, "invoices": n, "fields": len(scored), "wrong_fields_in_vision_alone": total_wrong,
            "review_rate_at_threshold": round(reviewed / len(scored), 4), "field_accuracy": {k: {f: (round(x, 4) if x is not None else None) for f, x in v.items()} for k, v in acc.items()},
            "curve_with_checks": curve(1), "curve_confidence_only": curve(2),
            "note": "Simulated readers on made-up invoices: this shows what the checks and routing add, not how accurate any real vision model is. "
                    "'vision with checks and review' is the accuracy of fields that were NOT sent to a person."}
