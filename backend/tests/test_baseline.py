import json
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.baseline import rules, scorecard, tfidf
from app.baseline.metrics import report
from app.db import DEV_PASSWORD
from app.main import app
from app.match.exceptions import ExceptionRecord
from app.taxonomy import CLASSES
from app.world.scorer import labelled_exceptions


def rec(**kw):
    base = dict(book_id=1, status="only_in_books", duplicate=False, gstin_valid=True, invno_valid=True, invno="INV-145",
                taxable=Decimal("1000.00"), deltas={}, date_delta_days=None, proposal_tier=None, proposal_candidates=0)
    return ExceptionRecord(**{**base, **kw})


@pytest.mark.parametrize("kw,expected", [
    (dict(status="mismatched", deltas={"taxable": "5.00"}), "INV_VALUE_DIFF"),
    (dict(status="mismatch_in_period"), "TIM_PERIOD_MISMATCH"),
    (dict(duplicate=True), "INV_DUPLICATE"),
    (dict(gstin_valid=False), "INV_WRONG_GSTIN"),
    (dict(proposal_tier="normalised_number", proposal_candidates=1), "INV_NUMBER_FORMAT"),
    (dict(proposal_tier="value_date", proposal_candidates=1), "INV_NUMBER_FORMAT"),
    (dict(proposal_tier="gstin_fix", proposal_candidates=1), "INV_WRONG_GSTIN"),
    (dict(), "SUP_LATE_FILING"),
    (dict(status="only_on_portal"), "UNKNOWN"),
])
def test_rules_baseline(kw, expected):
    assert rules.predict(rec(**kw)) == expected


def test_rules_only_ever_answer_with_a_known_class():
    for kw in (dict(), dict(duplicate=True), dict(status="only_on_portal")):
        assert rules.predict(rec(**kw)) in {*CLASSES, "UNKNOWN"}


def test_features_come_from_the_exception_record_only():
    fields = set(ExceptionRecord.__dataclass_fields__)
    assert fields == {"book_id", "status", "duplicate", "gstin_valid", "invno_valid", "invno", "taxable", "deltas",
                      "date_delta_days", "proposal_tier", "proposal_candidates", "number_match"}
    text = tfidf.text(rec(invno="ABC/26-27/0145", status="mismatched", deltas={"taxable": "5.00"}))
    assert not any(c.lower() in text.lower() for c in CLASSES), "a class name must never appear in the features"
    assert "ABC" not in text and "0145" not in text, "only the shape of the invoice number is used, not its characters"


def test_the_labelled_set_is_deterministic_and_counts_match_the_planted_causes():
    a, b = labelled_exceptions(1, 812), labelled_exceptions(1, 812)
    assert a == b
    counts = {}
    for _, label in a:
        counts[label] = counts.get(label, 0) + 1
    assert counts == {"SUP_LATE_FILING": 32, "INV_NUMBER_FORMAT": 41, "INV_VALUE_DIFF": 24}
    assert labelled_exceptions(1, 812) != labelled_exceptions(2, 812)


def test_metrics_on_a_known_confusion():
    r = report(["A", "A", "A", "B", "B"], ["A", "A", "B", "B", "C"])
    assert r["accuracy"] == pytest.approx(3 / 5)
    assert r["classes"]["A"] == {"precision": 1.0, "recall": pytest.approx(2 / 3), "support": 3, "predicted": 2}
    assert r["classes"]["B"] == {"precision": 0.5, "recall": 0.5, "support": 2, "predicted": 2}
    assert r["classes"]["C"] == {"precision": 0.0, "recall": None, "support": 0, "predicted": 1}
    assert r["confusion"] == {"A": {"A": 2, "B": 1}, "B": {"B": 1, "C": 1}}


def test_training_is_reproducible_from_the_seed():
    data = labelled_exceptions(11, 812)
    recs, labels = [r for r, _ in data], [l for _, l in data]
    m1, m2 = tfidf.train(recs, labels, seed=7), tfidf.train(recs, labels, seed=7)
    held = [r for r, _ in labelled_exceptions(21, 812)]
    assert tfidf.predict(m1, held) == tfidf.predict(m2, held)


def test_scorecard_is_reproducible_labelled_and_held_out():
    s1, s2 = scorecard.run(), scorecard.run()
    assert json.dumps(s1, sort_keys=True) == json.dumps(s2, sort_keys=True)
    assert s1["synthetic"] is True and "synthetic" in s1["label"].lower()
    assert not set(s1["train_seeds"]) & set(s1["heldout_seeds"]) and not {1, 2} & set(s1["heldout_seeds"] + s1["train_seeds"])
    assert set(s1["baselines"]) == {"rules", "tfidf_logreg"}
    for b in s1["baselines"].values():
        assert b["n"] == s1["heldout_exceptions"] and 0 <= b["accuracy"] <= 1 and b["confusion"] and b["classes"]
    assert s1["classes_without_examples"] == len(CLASSES) - 3


def test_the_baselines_are_checked_against_the_planted_labels_not_assumed_perfect():
    s = scorecard.run()
    for name, b in s["baselines"].items():
        assert set(b["classes"]) >= {"SUP_LATE_FILING", "INV_NUMBER_FORMAT", "INV_VALUE_DIFF"}, name
        assert b["classes"]["INV_VALUE_DIFF"]["support"] > 0


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_scorecard_endpoint_serves_the_same_numbers_to_any_signed_in_user(client):
    token = client.post("/api/login", json={"email": "executive@a.test", "password": DEV_PASSWORD}).json()["token"]
    r = client.get("/api/scorecard", headers={"authorization": f"Bearer {token}"})
    assert r.status_code == 200 and r.json() == json.loads(json.dumps(scorecard.run()))
    assert client.get("/api/scorecard").status_code == 401
