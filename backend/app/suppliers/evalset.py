"""Risk ranking compared on the full synthetic world: a rules-only score, a recency heuristic and a local logistic model (a stand-in for the
System 1 Score head, which is not run here). Features use only months before the one being scored; the model trains on earlier months than it is tested on."""
from collections import defaultdict
from datetime import date
from decimal import Decimal

import numpy as np
from scipy.stats import spearmanr
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from ..world import full, scorer
from . import feed, risk

TOP = 20


def _day(s: str) -> date:
    return date(int(s[-4:]), int(s[3:5]), int(s[:2]))


def _rows(w: dict, as_of_day: int, seed: str):
    periods = w["periods"]
    reg = defaultdict(list)
    for r in w["register"]:
        if r["kind"] == "invoice" and r["supplier_gstin"] != "UNREGISTERED":
            reg[(r["period"], r["supplier_gstin"])].append(r)
    fil = {(f["gstin"], f["period"]): f for f in w["supplier_filings"]}
    master = {m["gstin"]: m for m in w["supplier_master"]}
    portal = {(p["period"], p["ctin"], p["inum"]) for p in w["portal"]}
    miss = defaultdict(int)
    for m in scorer.supplier_side_missing(w):
        miss[(m["period"], m["gstin"])] += 1
    out = []
    for i, p in enumerate(periods):
        if i < 2:
            continue
        y, mo = int(p[:4]), int(p[5:7])
        as_of = date(y + (mo == 12), mo % 12 + 1, as_of_day)
        for (per, g), invs in reg.items():
            if per != p:
                continue
            if g not in master:  # a mistyped number: no supplier to score
                continue
            m = master[g]
            hist = [(fil[(g, q)], q) for q in periods[:i] if (g, q) in fil]
            sup = risk.Supplier(g, m["name"], m["status"], "regular", m["frequency"], m["einvoice_mandated"] == "True" or m["einvoice_mandated"] is True,
                                [h["late"] in (True, "True") for h, _ in hist],
                                [sum((q, g, r["invoice_no"]) not in portal for r in reg[(q, g)]) / len(reg[(q, g)]) for _, q in hist if reg.get((q, g))])
            f = fil.get((g, p))
            sup.feed = feed.observe(_day(f["filed_on"]) if f else None, as_of, seed, g, p)["state"]
            sup.irn_missing_share = sum(not r["irn"] for r in invs) / len(invs)
            tax = sum((Decimal(r["igst"]) + Decimal(r["cgst"]) + Decimal(r["sgst"]) for r in invs), Decimal(0))
            out.append({"i": i, "period": p, "gstin": g, "x": risk.features(sup), "stake": float(tax), "invoices": len(invs), "y": int(miss[(p, g)] > 0), "missing": miss[(p, g)]})
    return out


def run(seed: int = 101, n: int = 800, as_of_day: int = 9) -> dict:
    w = full.build_tenant("trader", seed, n)
    rows = _rows(w, as_of_day, f"feed:{seed}")
    train = [r for r in rows if r["i"] in (2, 3)]
    test = [r for r in rows if r["i"] >= 4]
    lr = LogisticRegression(max_iter=1000, class_weight="balanced").fit([r["x"] for r in train], [r["y"] for r in train])
    scorers = {"rules only": lambda r: risk.rules_score(r["x"]), "recency heuristic": lambda r: risk.recency_score(r["x"]),
               "local model (stand-in for System 1)": lambda r: float(lr.predict_proba([r["x"]])[0][1])}
    out = {}
    total_missing = sum(r["missing"] for r in test)
    for name, fn in scorers.items():
        sc = [fn(r) for r in test]
        y = [r["y"] for r in test]
        prec, rec, rec_score = [], 0, 0
        for per in sorted({r["period"] for r in test}):
            idx = [k for k, r in enumerate(test) if r["period"] == per]
            by_risk = sorted(idx, key=lambda k: -sc[k])[:TOP]
            by_loss = sorted(idx, key=lambda k: -(sc[k] * test[k]["stake"]))[:TOP]
            prec.append(sum(test[k]["y"] for k in by_risk) / TOP)
            rec += sum(test[k]["missing"] for k in by_loss)
            rec_score += sum(test[k]["missing"] for k in by_risk)
        out[name] = {"auc": round(float(roc_auc_score(y, sc)), 4), "spearman": round(float(spearmanr(sc, y)[0]), 4), "precision_at_20_by_risk": round(sum(prec) / len(prec), 4),
                     "missing_invoices_recalled_by_loss": round(rec / total_missing, 4), "missing_invoices_recalled_by_risk": round(rec_score / total_missing, 4)}
    return {"synthetic": True, "feed": f"simulated: {feed.LAG_DAYS}-day lag, {int(feed.GAP * 100)}% of suppliers not visible, looked at on day {as_of_day}",
            "train_rows": len(train), "test_rows": len(test), "positive_rate": round(sum(r["y"] for r in test) / len(test), 4),
            "missing_invoices": total_missing, "scorers": out,
            "note": "Precision and recall are for the first 20 suppliers of each of two held-out months, ranked either by risk alone or by risk times ITC at stake (the chase list order). The month's base rate of positives is the figure to beat. Positives are suppliers with at least one invoice missing from 2B for a supplier-side reason. "
                    "The feed is simulated and the world is synthetic; System 1's Score head was not run."}
