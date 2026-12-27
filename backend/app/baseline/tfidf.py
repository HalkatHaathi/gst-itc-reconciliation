"""TF-IDF plus logistic regression baseline over a text built from the exception record.

The text holds tokens for the status, validity flags, proposal tier, how the number compares with the look-alike's, the size and direction of each difference, and the
shape of the invoice number (digits as 9, capitals as A, lower case as a). It never holds supplier names, GSTINs or the
actual characters of the invoice number, so the model cannot memorise parties.
"""
import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from ..match.exceptions import ExceptionRecord


def _bucket(x: float) -> str:
    return "tiny" if x < 0.001 else "small" if x < 0.01 else "medium" if x < 0.1 else "large"


def text(r: ExceptionRecord) -> str:
    shape = re.sub(r"[a-z]", "a", re.sub(r"[A-Z]", "A", re.sub(r"[0-9]", "9", r.invno)))
    toks = [f"status_{r.status}", f"dup_{r.duplicate}", f"gstinvalid_{r.gstin_valid}", f"invnovalid_{r.invno_valid}",
            f"prop_{r.proposal_tier}", f"cand_{min(r.proposal_candidates, 3)}", f"shape_{shape}",
            f"haslower_{any(c.islower() for c in r.invno)}", f"len_{min(len(r.invno) // 4, 4)}"]
    toks += [f"sep_{c}" for c in sorted(set(re.sub(r"[A-Za-z0-9]", "", r.invno))) for c in [{"/": "slash", "-": "dash"}.get(c, "other")]]
    if r.number_match:
        toks.append(f"number_{r.number_match}")
    for field, d in sorted(r.deltas.items()):
        rel = abs(float(d)) / max(float(r.taxable), 1.0)
        toks += [f"delta_{field}_{'up' if float(d) > 0 else 'down'}", f"deltasize_{field}_{_bucket(rel)}"]
    return " ".join(toks)


def train(records: list, labels: list, seed: int):
    model = make_pipeline(TfidfVectorizer(token_pattern=r"\S+", lowercase=False),
                          LogisticRegression(max_iter=1000, C=10.0, random_state=seed))
    return model.fit([text(r) for r in records], labels)


def predict(model, records: list) -> list:
    return list(model.predict([text(r) for r in records]))
