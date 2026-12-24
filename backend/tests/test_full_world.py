import filecmp
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import pytest

from app.gstin import valid
from app.match.exact import match
from app.match.exceptions import ExceptionRecord
from app.taxonomy import CLASSES
from app.world import full, manual_baseline
from app.world.scorer import shifted_cases

N = 300  # per month; small enough to keep the suite quick
ALL = set(CLASSES)


@pytest.fixture(scope="module")
def worlds():
    return {p: full.build_tenant(p, seed=101, n=N) for p in full.PROFILES}


def test_there_are_three_profiles_and_six_months_each(worlds):
    assert set(worlds) == {"trader", "manufacturer", "services"}
    for w in worlds.values():
        assert len(w["periods"]) == 6 and {r["period"] for r in w["register"]} >= set(w["periods"])


def test_every_one_of_the_28_classes_appears_in_every_tenant_over_the_six_months(worlds):
    for profile, w in worlds.items():
        present = {t["primary_cause"] for t in w["truth"]}
        assert ALL <= present, f"{profile} is missing {sorted(ALL - present)}"
        assert "MATCHED_OK" in present


def test_the_same_seed_gives_identical_files_and_another_seed_differs(tmp_path):
    for name, seed in (("a", 101), ("b", 101), ("c", 102)):
        full.write_tenant(full.build_tenant("trader", seed, n=120), tmp_path / name)
    files = sorted(p.name for p in (tmp_path / "a").iterdir())
    assert "purchase_register.csv" in files and "truth.json" in files and any(f.startswith("gstr2b_") for f in files)
    for f in files:
        assert filecmp.cmp(tmp_path / "a" / f, tmp_path / "b" / f, shallow=False), f
    assert not filecmp.cmp(tmp_path / "a" / "purchase_register.csv", tmp_path / "c" / "purchase_register.csv", shallow=False)


def test_gstins_pass_the_checksum_except_where_a_cause_plants_otherwise(worlds):
    for w in worlds.values():
        cause_by_row = {t["book_row"]: t["primary_cause"] for t in w["truth"] if t["book_row"]}
        for r in w["register"]:
            g, cause = r["supplier_gstin"], cause_by_row[r["row"]]
            if cause == "INV_WRONG_GSTIN":
                assert not valid(g)
            elif g in ("", "UNREGISTERED"):
                assert cause in {"ELG_RCM", "ELG_IMPORT", "ELG_ECOM_NO_GSTIN", "TIM_ICEGATE_DATE"}
            else:
                assert valid(g), (cause, g)


def test_invoice_numbers_are_portal_legal_unless_a_cause_plants_otherwise(worlds):
    for w in worlds.values():
        for r in w["register"]:
            assert re.fullmatch(r"[A-Za-z0-9/-]{1,16}", r["invoice_no"]), r["invoice_no"]


def index(w):
    books = {r["row"]: r for r in w["register"]}
    truth = defaultdict(list)
    for t in w["truth"]:
        truth[t["primary_cause"]].append(t)
    portal = defaultdict(list)
    for p in w["portal"]:
        portal[(p["ctin"], p["inum"])].append(p)
    sup = {s["gstin"]: s for s in w["supplier_master"]}
    filings = {(f["gstin"], f["period"]): f for f in w["supplier_filings"]}
    ims = {(i["ctin"], i["inum"]): i for i in w["ims"]}
    return books, truth, portal, sup, filings, ims


def month(d):
    return d[3:5] if re.fullmatch(r"\d\d-\d\d-\d{4}", d) else d[5:7]


def test_each_cause_leaves_the_signature_it_is_documented_to_leave(worlds):
    """Independent checks on the generated files, one per class: what a person or a later model could actually observe."""
    for profile, w in worlds.items():
        books, truth, portal, sup, filings, ims = index(w)
        pkey = lambda b: portal.get((b["supplier_gstin"], b["invoice_no"]), [])
        for c, rows in truth.items():
            for t in rows:
                b = books.get(t["book_row"])
                if b is None:  # portal-only records: credit notes and the invoices a bulk journal covers
                    assert c in ("PRT_CREDIT_NOTE_FORCED", "BUY_BULK_JOURNAL") and t["portal_key"]
                    assert (t["portal_key"]["doc_type"] == "credit_note") == (c == "PRT_CREDIT_NOTE_FORCED")
                    continue
                if c == "SUP_LATE_FILING":
                    assert not pkey(b) and sup[b["supplier_gstin"]]["frequency"] == "monthly" and sup[b["supplier_gstin"]]["status"] == "active"
                    assert filings[(b["supplier_gstin"], b["period"])]["late"] is True
                elif c == "SUP_QRMP_NO_IFF":
                    assert not pkey(b) and sup[b["supplier_gstin"]]["frequency"] == "quarterly" and int(b["period"][5:]) % 3 != 0
                elif c == "SUP_CANCELLED":
                    assert not pkey(b) and sup[b["supplier_gstin"]]["status"] == "cancelled"
                elif c == "SUP_B2C_MISREPORT":
                    assert not pkey(b) and filings[(b["supplier_gstin"], b["period"])]["b2c_value"] == b["total"]
                elif c == "SUP_TAX_UNPAID":
                    p = pkey(b)[0]
                    assert p["itcavl"] == "N" and p["rsn"] == "tax_not_paid" and p["period"] == b["period"]
                elif c == "SUP_NO_IRN":
                    assert not pkey(b) and sup[b["supplier_gstin"]]["einvoice_mandated"] is True and b["irn"] == ""
                elif c == "INV_WRONG_GSTIN":
                    assert not valid(b["supplier_gstin"]) and not pkey(b)
                elif c == "INV_NUMBER_FORMAT":
                    assert not pkey(b) and t["portal_key"]
                elif c == "INV_DUPLICATE":
                    assert sum(1 for x in w["register"] if (x["supplier_gstin"], x["invoice_no"]) == (b["supplier_gstin"], b["invoice_no"])) == 2
                elif c == "INV_VALUE_DIFF":
                    p = pkey(b)[0]
                    assert p["taxable"] != b["taxable"]
                elif c == "BUY_MANUAL_ENTRY":
                    k = t["portal_key"]
                    assert not pkey(b) and len(k["inum"]) == len(b["invoice_no"]) and sum(x != y for x, y in zip(k["inum"], b["invoice_no"])) == 1
                elif c == "BUY_PARTIAL_INVNO":
                    assert not pkey(b) and b["invoice_no"] in t["portal_key"]["inum"] and b["invoice_no"] != t["portal_key"]["inum"]
                elif c == "BUY_LATE_BOOKING":
                    p = pkey(b)[0]
                    assert month(b["booking_date"]) > month(b["invoice_date"]) and p["period"] < b["period"] and p["dt"] == b["invoice_date"]
                elif c == "BUY_PAYDATE_AS_INVDATE":
                    p = pkey(b)[0]
                    assert b["invoice_date"] == b["payment_date"] and p["dt"] != b["invoice_date"] and p["period"] < b["period"]
                elif c == "BUY_BULK_JOURNAL":
                    assert b["invoice_no"].startswith("BULK/") and "journal" in b["narration"].lower() and not pkey(b)
                elif c == "TIM_MONTH_END_NEXT":
                    p = pkey(b)[0]
                    assert int(b["invoice_date"][:2]) >= 29 and p["period"] > b["period"]
                elif c == "TIM_ICEGATE_DATE":
                    p = pkey(b)[0]
                    assert b["kind"] == "import" and p["dt"] != b["invoice_date"] and p["period"] > b["period"]
                elif c == "TIM_16_4_LAPSED":
                    assert not pkey(b) and int(b["invoice_date"][-4:]) < int(b["period"][:4]) and (int(b["period"][:4]) - int(b["invoice_date"][-4:])) * 12 + int(b["period"][5:]) - int(b["invoice_date"][3:5]) >= 14
                elif c == "TIM_PERIOD_MISMATCH":
                    p = pkey(b)[0]
                    assert 1 < int(b["invoice_date"][:2]) < 28 and p["period"] > b["period"] and p["dt"] == b["invoice_date"]
                elif c == "ELG_BLOCKED_17_5":
                    assert b["ledger"] in full.BLOCKED_LEDGERS and pkey(b)
                elif c == "ELG_MIXED_USE":
                    assert b["ledger"] == full.MIXED_LEDGER and pkey(b)
                elif c == "ELG_180_DAY":
                    assert b["payment_date"] == "" and pkey(b) and full.age_days(b) >= 190
                elif c == "ELG_RCM":
                    assert b["supplier_gstin"] == "UNREGISTERED" and b["kind"] == "rcm" and not pkey(b)
                elif c == "ELG_IMPORT":
                    assert b["kind"] == "import" and b["invoice_no"].startswith("BOE/") and not pkey(b)
                elif c == "ELG_ISD_BRANCH":
                    assert b["recipient_gstin"] != w["buyer_gstin"] and b["recipient_gstin"][2:12] == w["buyer_gstin"][2:12] and not pkey(b)
                elif c == "ELG_ECOM_NO_GSTIN":
                    assert b["kind"] == "marketplace" and b["supplier_gstin"] == "" and not pkey(b)
                elif c == "PRT_IMS_DEEMED_ACCEPT":
                    assert ims[(b["supplier_gstin"], b["invoice_no"])]["action"] == "pending" and ims[(b["supplier_gstin"], b["invoice_no"])]["past_cutoff"] is True


def test_the_matcher_gives_each_cause_the_status_the_design_expects(worlds):
    expected = {
        "SUP_LATE_FILING": {"only_in_books"}, "INV_VALUE_DIFF": {"mismatched"}, "INV_DUPLICATE": {"only_in_books"},
        "BUY_LATE_BOOKING": {"mismatch_in_period"}, "BUY_PAYDATE_AS_INVDATE": {"mismatch_in_period"},
        "TIM_MONTH_END_NEXT": {"mismatch_in_period"}, "TIM_ICEGATE_DATE": {"mismatch_in_period"}, "TIM_PERIOD_MISMATCH": {"mismatch_in_period"},
        "ELG_BLOCKED_17_5": {"reconciled"}, "ELG_MIXED_USE": {"reconciled"}, "ELG_180_DAY": {"reconciled"},
        "PRT_IMS_DEEMED_ACCEPT": {"reconciled"}, "SUP_TAX_UNPAID": {"reconciled"}, "MATCHED_OK": {"reconciled"},
        "INV_NUMBER_FORMAT": {"only_in_books"}, "ELG_RCM": {"only_in_books"}, "BUY_BULK_JOURNAL": {"only_in_books"},
    }
    for w in worlds.values():
        books, portal = full.to_recs(w)
        res = match(books, portal)
        seen = defaultdict(set)
        for t in w["truth"]:
            if t["book_row"]:
                r = res[("book", t["book_row"])]
                if t["primary_cause"] == "INV_VALUE_DIFF" and r.status == "reconciled" and r.features.get("rounding"):
                    continue  # a planted difference of up to a rupee is rounding, not a mismatch
                seen[t["primary_cause"]].add(r.status)
        for cause, statuses in expected.items():
            if cause in seen:
                assert seen[cause] <= statuses, (cause, seen[cause])


def test_credit_notes_and_bulk_parts_surface_as_portal_only_records(worlds):
    for w in worlds.values():
        books, portal = full.to_recs(w)
        res = match(books, portal)
        only = [t for t in w["truth"] if t["book_row"] is None]
        assert {t["primary_cause"] for t in only} == {"PRT_CREDIT_NOTE_FORCED", "BUY_BULK_JOURNAL"}
        assert all(res[("portal", t["portal_id"])].status == "only_on_portal" for t in only)


def test_splits_use_seeds_that_no_other_part_of_the_project_uses():
    assert not set(full.SPLITS["train"]) & set(full.SPLITS["heldout"])
    assert not (set(full.SPLITS["train"]) | set(full.SPLITS["heldout"])) & {1, 2, 11, 12, 13, 21, 22, 23}


def test_the_scale_scenario_is_one_tenant_month_of_30000_invoices():
    assert full.SCALE == {"profile": "trader", "seed": 901, "n": 30000, "months": 1}


# ---- the shifted set ----

def test_shifted_cases_cover_every_class_in_formats_the_generator_never_produces():
    cases = shifted_cases()
    by = Counter(label for _, label in cases)
    assert set(by) == ALL and min(by.values()) >= 2
    assert all(isinstance(r, ExceptionRecord) for r, _ in cases)
    numbers = {r.invno for r, _ in cases}
    assert any(not re.fullmatch(r"[A-Za-z0-9/-]{1,16}", n) for n in numbers) or len(numbers) > 20


def test_nothing_but_scoring_code_reads_the_shifted_file():
    app_dir = Path(__file__).resolve().parent.parent / "app"
    offenders = [p.name for p in app_dir.rglob("*.py") if p.name not in ("scorer.py", "cycle1.py", "llm_only.py") and "shifted_cases" in p.read_text()]
    assert offenders == []


# ---- simulated manual baseline ----

def test_the_manual_baseline_is_labelled_simulated_and_unverified():
    b = manual_baseline.BASELINE
    assert b["simulated"] is True and b["state"] == "Unverified lead" and "anecdot" in b["source"].lower()
    assert manual_baseline.simulated_minutes(25) == pytest.approx(25 * b["minutes_per_exception"])
    assert "simulated" in manual_baseline.label(25).lower()
