"""Ledger and narration to category: a keyword map and a TF-IDF classifier."""
from functools import lru_cache

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, make_pipeline

from . import narrations
from .categories import CATEGORIES

VERSION = "tfidf-logreg/eligibility-narrations/seeds-1-2-3"

KEYWORDS = {  # the simple baseline: English words a bookkeeper would look for
    "MOTOR_VEHICLE": ("car", "vehicle", "motor", "petrol", "diesel", "tyre", "taxi"),
    "FOOD_BEVERAGE": ("food", "lunch", "dinner", "catering", "tea", "snack", "beverage", "canteen", "meal"),
    "CLUB_MEMBERSHIP": ("club", "gym", "membership", "fitness"),
    "CONSTRUCTION": ("construction", "civil", "building", "shed", "cement"),
}


def keyword_predict(ledger: str, narration: str) -> str:
    t = narrations.text_of(ledger, narration).lower()
    for label, words in KEYWORDS.items():
        if any(w in t for w in words):
            return label
    return "NONE"


def _fit(rows: list[dict]):
    pipe = make_pipeline(
        FeatureUnion([("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), lowercase=True)), ("word", TfidfVectorizer(lowercase=True))]),
        LogisticRegression(max_iter=2000, C=20.0, random_state=1))
    return pipe.fit([narrations.text_of(r["ledger"], r["narration"]) for r in rows], [r["label"] for r in rows])


@lru_cache(maxsize=1)
def model():
    return _fit(narrations.split("train"))


def tfidf_predict(ledger: str, narration: str) -> tuple[str, float, dict]:
    m = model()
    probs = dict(zip(m.classes_, (float(x) for x in m.predict_proba([narrations.text_of(ledger, narration)])[0])))
    top = max(probs, key=probs.get)
    return top, probs[top], probs


def choose_category(ledger: str, narration: str) -> dict:
    """Returns {category, p, route, source, reason} from the TF-IDF model."""
    cat, p, _ = tfidf_predict(ledger, narration)
    return {"category": cat, "p": p, "route": "local", "source": "local model", "reason": ""}
