import filecmp
import re
from collections import Counter
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import DEV_PASSWORD, connect
from app.gstin import checksum, valid
from app.main import app
from app.world.generate import build, write_files
from app.world.scorer import planted_counts

N = 812


@pytest.fixture(scope="module")
def world():
    return build(seed=1, n=N)


def test_gstin_checksum_accepts_a_known_good_number_and_rejects_a_typo():
    assert valid("27AAPFU0939F1ZV")
    assert not valid("27AAPFU0939F1ZW")
    assert not valid("27AAPFU0939F1Z")


def test_every_generated_gstin_passes_its_checksum(world):
    gstins = {r["supplier_gstin"] for r in world["register"]} | {world["buyer_gstin"]}
    assert len(gstins) > 40 and all(valid(g) for g in gstins)
    assert all(checksum(g[:14]) == g[14] for g in gstins)


def test_same_seed_gives_byte_identical_files_and_another_seed_differs(tmp_path):
    for name, seed in (("a", 1), ("b", 1), ("c", 2)):
        write_files(build(seed=seed, n=N), tmp_path / name)
    names = ["purchase_register.csv", "gstr2b.json", "truth.json"]
    for f in names:
        assert filecmp.cmp(tmp_path / "a" / f, tmp_path / "b" / f, shallow=False)
    assert not filecmp.cmp(tmp_path / "a" / "purchase_register.csv", tmp_path / "c" / "purchase_register.csv", shallow=False)


def test_truth_covers_every_register_row_with_the_three_planted_causes(world):
    truth = world["truth"]
    assert [t["book_row"] for t in truth] == list(range(1, N + 1))
    counts = Counter(t["primary_cause"] for t in truth)
    assert counts == {"SUP_LATE_FILING": 32, "INV_NUMBER_FORMAT": 41, "INV_VALUE_DIFF": 24, "MATCHED_OK": N - 97}
    assert all(t["correct_action"] for t in truth)


def test_planted_causes_show_up_in_the_data_as_described(world):
    portal = {(b["ctin"], i["inum"]): i for b in world["gstr2b"]["data"]["docdata"]["b2b"] for i in b["inv"]}
    reg = {r["row"]: r for r in world["register"]}
    assert len(portal) == N - 32
    for t in world["truth"]:
        book, key = reg[t["book_row"]], t["portal_key"]
        cause = t["primary_cause"]
        if cause == "SUP_LATE_FILING":
            assert key is None
        else:
            row = portal[(key["ctin"], key["inum"])]
            same_no = book["invoice_no"] == key["inum"]
            same_val = f"{row['items'][0]['txval']:.2f}" == book["taxable"]
            assert same_no == (cause != "INV_NUMBER_FORMAT")
            assert same_val == (cause != "INV_VALUE_DIFF")


def test_invoice_numbers_are_portal_legal_and_cover_the_messy_variants(world):
    numbers = [r["invoice_no"] for r in world["register"]]
    numbers += [i["inum"] for b in world["gstr2b"]["data"]["docdata"]["b2b"] for i in b["inv"]]
    assert all(re.fullmatch(r"[A-Za-z0-9/-]{1,16}", n) for n in numbers)
    kinds = {t["detail"]["variant"] for t in world["truth"] if t["primary_cause"] == "INV_NUMBER_FORMAT"}
    assert kinds == {"leading_zeros", "separator", "fy_compact", "fy_drop", "fy_order", "prefix_swap", "case"}


def test_pipeline_code_never_reads_the_truth_file_only_the_scorer_does():
    app_dir = Path(__file__).resolve().parent.parent / "app"
    allowed = {"db.py", "world/generate.py", "world/load.py", "world/scorer.py", "world/full.py"}
    offenders = [
        p.relative_to(app_dir).as_posix()
        for p in app_dir.rglob("*.py")
        if p.relative_to(app_dir).as_posix() not in allowed and "truth" in p.read_text().lower()
    ]
    assert offenders == []


def test_worlds_are_loaded_into_the_app():
    with TestClient(app) as client:
        token = client.post("/api/login", json={"email": "executive@a.test", "password": DEV_PASSWORD}).json()["token"]
        month = client.get("/api/months", headers={"authorization": f"Bearer {token}"}).json()[0]
        tid = connect().execute("select id from tenant where name = 'Demo A'").fetchone()["id"]
        with connect() as conn:
            counts = planted_counts(conn, tid)
    assert (month["books"], month["portal"], month["invoice_count"]) == (N, N - 32, N)
    assert counts["SUP_LATE_FILING"] == 32 and sum(counts.values()) == N
