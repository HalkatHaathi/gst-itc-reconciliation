"""The local cause model: the one the scorecard measures, trained once per process on synthetic worlds with every cause planted.

In a real deployment this would be trained on the tenant's own reviewed history.
"""
from . import calibration, tfidf

N, MONTHS = 400, 6  # the size `POST /api/calibration/apply` fits by default, so its cut-offs belong to this model
VERSION = calibration.model_version(months=MONTHS, n=N)
NAME = "local TF-IDF + logistic regression (all causes, synthetic training data)"


def choose_cause(rec) -> tuple[str, float]:
    m = calibration.fit_model(N, MONTHS)
    known = dict(zip(m.classes_, (float(x) for x in m.predict_proba([tfidf.text(rec)])[0])))
    cause = str(max(known, key=known.get))
    return cause, known[cause]
