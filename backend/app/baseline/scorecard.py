"""Scores both baselines on exceptions from seeds they were not trained on. Deterministic: same arguments, same numbers."""
from functools import lru_cache

from ..taxonomy import CLASSES
from ..world.scorer import labelled_exceptions
from . import rules, tfidf
from .metrics import report

LABEL = "Synthetic data only. Numbers describe fictional businesses made by this project's own generator, not real filings."
NOTE = ("The generator plants three causes so far, and the rules were written for exactly those signals, so high scores here "
        "are expected and say little about real data. There is no shifted set yet; until there is, treat every number as optimistic.")


@lru_cache(maxsize=8)
def _run(train_seeds: tuple, heldout_seeds: tuple, n: int) -> dict:
    train = [x for s in train_seeds for x in labelled_exceptions(s, n)]
    held = [x for s in heldout_seeds for x in labelled_exceptions(s, n)]
    recs, actual = [r for r, _ in held], [l for _, l in held]
    model = tfidf.train([r for r, _ in train], [l for _, l in train], seed=train_seeds[0])
    seen = {l for _, l in train} | set(actual)
    return {
        "synthetic": True, "label": LABEL, "note": NOTE,
        "train_seeds": list(train_seeds), "heldout_seeds": list(heldout_seeds), "invoices_per_world": n,
        "train_exceptions": len(train), "heldout_exceptions": len(held),
        "classes_without_examples": len(set(CLASSES) - seen),
        "baselines": {
            "rules": report(actual, [rules.predict(r) for r in recs]),
            "tfidf_logreg": report(actual, tfidf.predict(model, recs)),
        },
    }


def run(train_seeds=(11, 12, 13), heldout_seeds=(21, 22, 23), n=812) -> dict:
    return _run(tuple(train_seeds), tuple(heldout_seeds), n)
