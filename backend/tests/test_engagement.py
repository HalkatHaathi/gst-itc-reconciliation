import re
from pathlib import Path

from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD
from app.main import app
from app import results

E = Path(__file__).resolve().parent.parent / "engagement"
TRUST = (E / "trust-note.md").read_text()
DEMO = (E / "demo-script.md").read_text()
PLAN = (E / "two-week-plan.md").read_text()
ONBOARD = (E / "onboarding-runbook.md").read_text()


def test_the_trust_note_says_what_goes_to_which_provider_and_how_to_turn_each_model_off():
    for who in ("Strong model", "Small model", "Vision model", "Embeddings"):
        assert f"| {who}" in TRUST
    rows = [r for r in TRUST.splitlines() if re.match(r"\| (Strong|Small|Vision)", r)]
    assert len(rows) == 3 and all(r.count("|") == 5 for r in rows)
    assert "Disable the strong slot" in TRUST and "Disable the small slot" in TRUST and "Disable the vision slot" in TRUST
    assert "whole picture of the bill" in TRUST and "supplier's name" in TRUST  # the two things that leave the building and are easy to miss
    for line in ("Nothing is filed and nothing is sent", "A person approves", "Needs CA"):
        assert line in TRUST
    assert "Review status: Not reviewed" in TRUST


def test_the_demo_script_has_ten_steps_in_ten_minutes_and_matches_the_test_that_runs_it():
    steps = re.findall(r"^\| (D\d+) \| ([\d.]+) \|", DEMO, re.M)
    assert [s for s, _ in steps] == [f"D{i}" for i in range(1, 11)]
    assert sum(float(m) for _, m in steps) == 10.0
    test = (Path(__file__).parent / "test_demo.py").read_text()
    for needle in ("/api/intake/photo", "/decision", "/match", "/explain", "/api/notices", "/recompute", "/evidence", "/reply", "/ready"):
        assert needle in test
    assert "photo" in DEMO.lower() and "signed decision" in DEMO and "draft the reply" in DEMO.lower()


def test_the_two_week_plan_covers_shadowing_real_exports_baseline_parallel_run_and_the_cas_decisions():
    low = PLAN.lower()
    for need in ("shadow the monthly cycle", "collect a month of real exports under that agreement", "measure the manual baseline", "in parallel without acting", "compare with the ca's final decisions", "agree the next month"):
        assert need in low
    days = re.findall(r"^\| ([\d]+(?: to \d+)?) \|", PLAN, re.M)
    assert days[0] == "1 to 2" and days[-1] == "14"
    assert "Not reviewed" in PLAN and "A plan, not something done" in PLAN


def test_the_onboarding_runbook_has_timed_steps_and_names_the_ca_items():
    rows = re.findall(r"^\| (\d+) \| .+ \| .+ \| .+ \|$", ONBOARD, re.M)
    assert len(rows) == 10 and "Needs CA" in ONBOARD and "Section 16(4)" in ONBOARD


def test_the_results_page_separates_measured_from_simulated_and_lists_what_does_not_work():
    with TestClient(app) as c:
        assert c.get("/api/results").status_code == 401
        t = c.post("/api/login", json={"email": "executive@a.test", "password": DEV_PASSWORD}).json()["token"]
        r = c.get("/api/results", headers={"authorization": f"Bearer {t}"}).json()
    assert r["label"].startswith("Synthetic") and r["real_world"].startswith("None")
    assert len(r["measured_on_synthetic_data"]) >= 5 and len(r["depends_on_simulated_inputs"]) >= 3
    sim = " ".join(i["name"] + i["note"] for i in r["depends_on_simulated_inputs"]).lower()
    assert "simulated" in sim and "feed" in sim and "readers" in sim
    assert "real model" in r["real_world"]
    nw = r["not_working_yet"]
    assert nw and {x["kind"] for x in nw} <= set(results.SHOWN)
    registered = [m for m in re.finditer(r"^### (OI-\d+) .*\n- \*\*Kind:\*\* (.+)$", results.REGISTER.read_text(), re.M) if m.group(2).strip() in results.SHOWN]
    assert len(nw) == len(registered) > 20  # every unbuilt, unrun or limited item in the register is listed, none left out
    assert all(i["value"] not in (None, "", {}) for i in r["measured_on_synthetic_data"])
