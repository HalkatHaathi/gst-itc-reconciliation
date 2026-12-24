"""Category accuracy and calibration on held-out and shifted narrations, for the keyword map and the TF-IDF model.
"""
from functools import lru_cache

from ..baseline.calibration import ece, reliability
from . import classify, narrations

TAGS = ("en", "hi_en", "abbr")


def _score(rows: list[dict], pred: list[str], conf: list[float] | None) -> dict:
    ok = [p == r["label"] for p, r in zip(pred, rows)]
    out = {"n": len(rows), "accuracy": round(sum(ok) / len(ok), 4),
           "by_tag": {t: {"n": sum(r["tag"] == t for r in rows), "accuracy": round(sum(o for o, r in zip(ok, rows) if r["tag"] == t) / max(1, sum(r["tag"] == t for r in rows)), 4)} for t in TAGS},
           "by_class": {}}
    for c in narrations.PHRASES:
        idx = [i for i, r in enumerate(rows) if r["label"] == c]
        out["by_class"][c] = {"n": len(idx), "recall": round(sum(ok[i] for i in idx) / max(1, len(idx)), 4),
                              "precision": round(sum(ok[i] for i, p in enumerate(pred) if p == c) / max(1, sum(p == c for p in pred)), 4)}
    if conf is not None:
        out["calibration"] = {"ece": round(ece(conf, ok), 4), "bins": reliability(conf, ok, bins=5)}
    return out


@lru_cache(maxsize=1)
def baselines() -> dict:
    sets = {"heldout": narrations.split("heldout"), "shifted": narrations.SHIFTED}
    out = {"classes": list(narrations.PHRASES), "tfidf_version": classify.VERSION, "sets": {}}
    for name, rows in sets.items():
        kw = [classify.keyword_predict(r["ledger"], r["narration"]) for r in rows]
        tf = [classify.tfidf_predict(r["ledger"], r["narration"]) for r in rows]
        out["sets"][name] = {"keyword": _score(rows, kw, None), "tfidf": _score(rows, [t[0] for t in tf], [t[1] for t in tf])}
    out["note"] = ("Synthetic narrations. Held-out lines come from the same phrase pools as training, so that number is optimistic; the shifted set (60 hand-written lines, 12 per class, "
                   "in new wording, Hindi-English and abbreviations) is the honest one.")
    return out
