"""The local cause model. Trained once per process on synthetic worlds (seeds 11-13).

In a real deployment this would be trained on the tenant's own reviewed history; here it is synthetic, so its
probabilities are not calibrated and the route shown to the user says so.
"""
from functools import lru_cache

from ..world.scorer import labelled_exceptions
from . import tfidf

VERSION = "tfidf-logreg/demo-world/seeds-11-13"
NAME = "local TF-IDF + logistic regression (synthetic training data, uncalibrated)"


@lru_cache(maxsize=1)
def model():
    data = [x for seed in (11, 12, 13) for x in labelled_exceptions(seed, 812)]
    return tfidf.train([r for r, _ in data], [l for _, l in data], seed=11)


def choose_cause(rec) -> tuple[str, float]:
    m = model()
    known = dict(zip(m.classes_, (float(x) for x in m.predict_proba([tfidf.text(rec)])[0])))
    cause = max(known, key=known.get)
    return cause, known[cause]
