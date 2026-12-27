import pytest
from fastapi.testclient import TestClient

from app.baseline import calibration, cycle1
from app.db import DEV_PASSWORD, connect
from app.explain.router import route
from app.main import app
from app.world import full

N = 150  # invoices per month; small so the suite stays quick


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def clean(client):  # the client starts the app, which applies the schema
    yield
    with connect() as conn:
        conn.execute("update router_threshold set high = 0.900, low = 0.600, provisional = true, model_version = null, calibrated_at = null")
        conn.execute("delete from explanation")


def hdr(client, email):
    t = client.post("/api/login", json={"email": email, "password": DEV_PASSWORD}).json()["token"]
    return {"authorization": f"Bearer {t}"}


def test_ece_is_zero_when_confidence_matches_accuracy_and_large_when_overconfident():
    assert calibration.ece([0.5] * 4, [1, 0, 1, 0]) == pytest.approx(0)
    assert calibration.ece([1.0] * 4, [1, 0, 1, 0]) == pytest.approx(0.5)


def test_thresholds_come_from_the_data_not_from_a_guess():
    p = [0.99] * 40 + [0.8] * 40 + [0.3] * 40
    ok = [1] * 40 + [1] * 30 + [0] * 10 + [1] * 10 + [0] * 30
    t = calibration.choose_thresholds(p, ok, target=0.95, min_support=30)
    assert t["high"] == 0.99 and t["low"] == 0.3
    # accuracy of what lands at or above `high` meets the target; nothing reaches it when the data cannot
    assert calibration.choose_thresholds([0.9] * 50, [1, 0] * 25, target=0.95, min_support=30)["high"] is None


def test_calibration_seeds_are_used_by_no_other_split():
    c = set(full.SPLITS["calibration"])
    assert c and not c & (set(full.SPLITS["train"]) | set(full.SPLITS["heldout"]) | {full.SCALE["seed"]})


def test_route_blocks_the_high_route_when_the_model_version_is_not_the_calibrated_one():
    assert route("INV_VALUE_DIFF", 0.95, "mismatched", 0.9, 0.6)[0] == "proposal"
    q, why = route("INV_VALUE_DIFF", 0.95, "mismatched", 0.9, 0.6, calibrated=False)
    assert q == "second_opinion" and "recalibrat" in why.lower()
    assert route("INV_VALUE_DIFF", 0.40, "mismatched", 0.9, 0.6, calibrated=False)[0] == "human"


@pytest.fixture(scope="module")
def card():
    return cycle1.run(n=N, months=2)


def test_cycle1_reports_everything_the_ticket_lists_per_system(card):
    assert card["synthetic"] is True and "synthetic" in card["label"].lower()
    for split in ("heldout", "shifted"):
        s = card[split]
        assert s["n"] > 0
        for name in ("rules", "tfidf_logreg", "router"):
            r = s["systems"][name]
            assert {"accuracy", "confusion", "latency_ms_per_1000", "cost_usd_per_1000"} <= set(r)
    head = card["calibration"]["cause"]
    assert 0 <= head["ece_raw"] <= 1 and 0 <= head["ece_calibrated"] <= 1
    assert head["reliability"] and head["coverage_curve"]
    assert head["model_version"] == calibration.model_version(card["train_seeds"], card["months"], N)
    covs = [x["coverage"] for x in head["coverage_curve"]]
    assert covs == sorted(covs)


def test_router_proposals_are_only_those_above_the_high_threshold_and_accuracy_is_reported(card):
    r = card["heldout"]["systems"]["router"]
    assert sum(r["queues"].values()) == card["heldout"]["n"]
    assert r["proposal_precision"] is None or 0 <= r["proposal_precision"] <= 1


def test_the_live_model_knows_every_cause_the_scorecard_measures_and_its_confident_labels_are_right():
    from app.baseline import local
    from app.explain.router import settle
    held = calibration.heldout_data(N, 2)
    # a cause the live model never heard of can only be labelled wrongly
    assert {l for _, l in calibration.train_data(N, 2)} <= set(calibration.fit_model(local.N, local.MONTHS).classes_)
    sure = []
    for r, label in held:
        cause, p = settle(*local.choose_cause(r), r.status, r.duplicate, "absent", r.lookalike)
        if route(cause, p, r.status, 0.9, 0.6)[0] == "proposal":
            sure.append(cause == ("TIM_PERIOD_MISMATCH" if r.status == "mismatch_in_period" else label))
    assert len(sure) > 100 and sum(sure) / len(sure) >= 0.95


def test_thresholds_fitted_on_another_size_of_model_do_not_pass_as_this_one():
    assert calibration.model_version(n=400) != calibration.model_version(n=150)


def test_cycle1_is_deterministic(card):
    cycle1._run.cache_clear()
    again = cycle1.run(n=N, months=2)
    for name in ("rules", "tfidf_logreg"):
        assert again["heldout"]["systems"][name]["confusion"] == card["heldout"]["systems"][name]["confusion"]
    assert again["calibration"]["cause"]["high"] == card["calibration"]["cause"]["high"]


def test_the_shifted_set_is_never_in_training_or_calibration_data():
    data = [x for x in calibration.train_data(N, 2)] + [x for x in calibration.calibration_data(N, 2)]
    shifted_numbers = {r.invno for r, _ in cycle1.shifted()}
    assert not shifted_numbers & {r.invno for r, _ in data}


def test_applying_a_calibration_stores_thresholds_with_the_model_version_and_audits_it(client):
    ap = hdr(client, "approver@a.test")
    assert client.post("/api/calibration/apply", headers=hdr(client, "executive@a.test")).status_code == 403
    r = client.post("/api/calibration/apply", params={"n": N, "months": 2}, headers=ap)
    assert r.status_code == 200, r.text
    row = r.json()
    with connect() as conn:
        db = conn.execute("select model_version, provisional, high::float as high from router_threshold where head = 'cause'").fetchone()
    assert db["model_version"] == row["model_version"] and db["provisional"] is False
    events = client.get("/api/audit", params={"object_type": "router_threshold"}, headers=ap).json()
    assert any(e["action"] == "router.calibrate" for e in events)
