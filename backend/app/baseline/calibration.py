"""Calibration of the cause head: how often a stated confidence is right, and the thresholds that follow from it.

Three disjoint seed sets: the model trains on `train`, thresholds are chosen on `calibration`, and everything is scored on
`heldout`. The shifted set is used by none of them. Thresholds are in raw confidence units and belong to one model version.
"""
from functools import lru_cache

import sklearn
from sklearn.isotonic import IsotonicRegression

from ..world import full
from ..world.scorer import full_exceptions
from . import tfidf

TARGET_PRECISION = 0.95  # of what is offered as a proposal, at least this share must be right on the calibration seeds
MIN_SUPPORT = 30


def model_version(train_seeds=None, months: int = 6, n: int = 400) -> str:
    seeds = train_seeds or full.SPLITS["train"]
    return f"tfidf-logreg-numbers/full-world/seeds-{'-'.join(map(str, seeds))}/months-{months}/invoices-{n}/sklearn-{sklearn.__version__}"


@lru_cache(maxsize=8)
def _data(split: str, n: int, months: int) -> tuple:
    return tuple(x for p in full.PROFILES for s in full.SPLITS[split] for x in full_exceptions(p, s, n, months))


def train_data(n: int, months: int = 6): return list(_data("train", n, months))
def calibration_data(n: int, months: int = 6): return list(_data("calibration", n, months))
def heldout_data(n: int, months: int = 6): return list(_data("heldout", n, months))


@lru_cache(maxsize=4)
def fit_model(n: int, months: int = 6):
    d = train_data(n, months)
    return tfidf.train([r for r, _ in d], [l for _, l in d], seed=full.SPLITS["train"][0])


def predict_with_confidence(model, recs: list) -> tuple[list, list]:
    probs = model.predict_proba([tfidf.text(r) for r in recs])
    top = probs.argmax(axis=1)
    return [model.classes_[i] for i in top], [float(probs[k, i]) for k, i in enumerate(top)]


def reliability(conf: list, correct: list, bins: int = 10) -> list:
    out = []
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, c in enumerate(conf) if lo <= c < hi or (b == bins - 1 and c == 1.0)]
        if idx:
            out.append({"lo": lo, "hi": hi, "n": len(idx), "confidence": sum(conf[i] for i in idx) / len(idx), "accuracy": sum(correct[i] for i in idx) / len(idx)})
    return out


def ece(conf: list, correct: list, bins: int = 10) -> float:
    """Expected calibration error: bin-size-weighted gap between stated confidence and actual accuracy."""
    return sum(b["n"] * abs(b["confidence"] - b["accuracy"]) for b in reliability(conf, correct, bins)) / len(conf) if conf else 0.0


def coverage_curve(conf: list, correct: list, steps: int = 10) -> list:
    """Accuracy when only the most confident `coverage` share of items is answered."""
    order = sorted(range(len(conf)), key=lambda i: -conf[i])
    out = []
    for k in range(1, steps + 1):
        m = max(1, round(len(order) * k / steps)) if order else 0
        top = order[:m]
        if top:
            out.append({"coverage": m / len(order), "accuracy": sum(correct[i] for i in top) / m, "threshold": conf[top[-1]]})
    return out


def choose_thresholds(conf: list, correct: list, target: float = TARGET_PRECISION, min_support: int = MIN_SUPPORT) -> dict:
    """Thresholds in raw confidence units, read off the calibration curve (isotonic fit of correctness against confidence).
    high: the lowest confidence whose calibrated accuracy is at least `target`, with at least `min_support` items at or above it (None if none).
    low: the highest confidence whose calibrated accuracy is below one half."""
    values = sorted(set(conf))
    iso = IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip").fit(conf, correct)
    acc = dict(zip(values, iso.predict(values)))
    high = next((t for t in values if acc[t] >= target and sum(p >= t for p in conf) >= min_support), None)
    low = max((t for t in values if acc[t] < 0.5), default=0.0)
    if high is not None:
        low = min(low, high)
    return {"high": high, "low": low}


def fit(n: int, months: int = 6) -> dict:
    """Thresholds for the cause head from the calibration seeds, plus how well calibrated the model is on the held-out seeds."""
    model = fit_model(n, months)
    cal = calibration_data(n, months)
    pred, conf = predict_with_confidence(model, [r for r, _ in cal])
    ok = [int(p == l) for p, (_, l) in zip(pred, cal)]
    t = choose_thresholds(conf, ok)
    held = heldout_data(n, months)
    hpred, hconf = predict_with_confidence(model, [r for r, _ in held])
    hok = [int(p == l) for p, (_, l) in zip(hpred, held)]
    iso = IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip").fit(conf, ok)
    return {
        "head": "cause", "model_version": model_version(months=months, n=n), "calibration_exceptions": len(cal), "heldout_exceptions": len(held),
        "target_precision": TARGET_PRECISION, "high": t["high"] if t["high"] is not None else 1.0, "low": t["low"], "proposals_enabled": t["high"] is not None,
        "ece_raw": ece(hconf, hok), "ece_calibrated": ece([float(x) for x in iso.predict(hconf)], hok),
        "reliability": reliability(hconf, hok), "coverage_curve": coverage_curve(hconf, hok),
    }
