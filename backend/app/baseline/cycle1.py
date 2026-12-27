"""Cycle-1 scorecard: rules, TF-IDF + logistic regression and the router, on held-out seeds and on the shifted set."""
import time
from functools import lru_cache

from ..explain.router import route, settle
from ..taxonomy import CLASSES
from ..world import full, manual_baseline
from ..world.scorer import shifted_cases
from . import calibration, rules
from .metrics import report

LABEL = "Synthetic data only. Fictional businesses made by this project's own generator, plus 56 shifted cases written by the same author. Not real filings."
NOTE = ("Only the 22 classes that surface as matching exceptions are scored; six eligibility and IMS classes reconcile cleanly and need the later "
        "eligibility tickets. The records carry only status, number shape, validity flags and difference sizes, so classes that look alike in those "
        "(for example a mistyped number versus a different number format) are expected to be confused.")


def shifted():
    return shifted_cases()


def _timed(fn, n: int):
    t = time.perf_counter()
    out = fn()
    return out, (time.perf_counter() - t) * 1000 * 1000 / max(n, 1)


def _score(cases: list, model, high: float, low: float) -> dict:
    recs, actual = [r for r, _ in cases], [l for _, l in cases]
    n = len(cases)
    rule_pred, rule_ms = _timed(lambda: [rules.predict(r) for r in recs], n)
    (pred, conf), tf_ms = _timed(lambda: calibration.predict_with_confidence(model, recs), n)
    # The router is scored as the live explainer uses it: what the records prove or cannot support is settled first.
    settled = [settle(c, p, r.status, r.duplicate, "absent", r.lookalike) for c, p, r in zip(pred, conf, recs)]
    routed, route_ms = _timed(lambda: [route(c, p, r.status, high, low) for (c, p), r in zip(settled, recs)], n)
    queues = {"proposal": 0, "second_opinion": 0, "human": 0}
    for q, _ in routed:
        queues[q] += 1
    take = [i for i, (q, _) in enumerate(routed) if q == "proposal"]
    # Every cause of an invoice reported in another month counts as "different months", which is all the router claims.
    broad = ["TIM_PERIOD_MISMATCH" if r.status == "mismatch_in_period" else a for a, r in zip(actual, recs)]
    rep = report([broad[i] for i in take], [settled[i][0] for i in take])
    local = {"cost_usd_per_1000": 0.0, "cost_note": "no per-call charge; local compute only"}
    return {"n": n, "systems": {
        "rules": {**report(actual, rule_pred), **local, "latency_ms_per_1000": rule_ms},
        "tfidf_logreg": {**report(actual, pred), **local, "latency_ms_per_1000": tf_ms},
        "router": {**rep, **local, "latency_ms_per_1000": tf_ms + route_ms, "queues": queues, "proposal_coverage": len(take) / n if n else None,
                   "proposal_precision": rep["accuracy"],
                   "note": "Accuracy and confusion cover only what the router offers as proposals; the rest goes to a person or a second opinion. "
                           "An invoice the portal has in another month counts as right when it is called that, whatever made the months differ."},
    }}


@lru_cache(maxsize=4)
def _run(n: int, months: int) -> dict:
    model = calibration.fit_model(n, months)
    cal = calibration.fit(n, months)
    return {
        "synthetic": True, "label": LABEL, "note": NOTE, "invoices_per_month": n, "months": months,
        "train_seeds": list(full.SPLITS["train"]), "calibration_seeds": list(full.SPLITS["calibration"]), "heldout_seeds": list(full.SPLITS["heldout"]),
        "classes_scored": len({l for _, l in calibration.heldout_data(n, months)} | {l for _, l in shifted()}), "classes_total": len(CLASSES),
        "calibration": {"cause": cal},
        "heldout": _score(calibration.heldout_data(n, months), model, cal["high"], cal["low"]),
        "shifted": _score(shifted(), model, cal["high"], cal["low"]),
        "manual_baseline": manual_baseline.BASELINE,
    }


def run(n: int = 400, months: int = 6) -> dict:
    return _run(n, months)
