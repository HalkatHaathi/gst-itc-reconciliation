"""One page of results: figures measured on synthetic data, figures that depend on simulated inputs, and a plain list of what does not work yet.
Nothing here is a real-world result. The figures are computed when asked, from the same evaluations the other pages use."""
import re
from pathlib import Path

from fastapi import APIRouter, Depends

from .auth import User, current_user
from .baseline import cycle1
from .eligibility import rcm_eval
from .intake import evalset as intake_eval
from .intake import photo_eval
from .notice import evalset as notice_eval
from .suppliers import draft_eval
from .suppliers import evalset as chase_eval

router = APIRouter()
REGISTER = Path(__file__).resolve().parent.parent / "OPEN_ITEMS.md"
SHOWN = ("Not run", "Not built", "Limit", "Needs CA", "Needs owner")
pct = lambda x: "n/a" if x is None else f"{x * 100:.1f}%"


def not_working() -> list[dict]:
    out = []
    for m in re.finditer(r"^### (OI-\d+) · (?:ticket )?([^·]+?) · (.+?)\n- \*\*Kind:\*\* (.+?)\n- \*\*What:\*\* (.+?)\n", REGISTER.read_text(), re.M):
        if m.group(4).strip() in SHOWN:
            out.append({"id": m.group(1), "ticket": m.group(2).strip(), "title": m.group(3).strip(), "kind": m.group(4).strip(), "what": m.group(5).strip()})
    return out


def _item(name, value, note=""):
    return {"name": name, "value": value, "note": note}


@router.get("/api/results")
def results(user: User = Depends(current_user)):
    c = cycle1.run()
    ho, sh = c["heldout"]["systems"], c["shifted"]["systems"]
    mapping, photo, rcm, draft, notice, chase = intake_eval.run(), photo_eval.run(), rcm_eval.run(), draft_eval.run(), notice_eval.run(), chase_eval.run()
    best = lambda r: {k: v for k, v in r["scorers"].items()}
    measured = [
        _item("Cause of a mismatch, held-out seeds", {k: pct(ho[k]["accuracy"]) for k in ("rules", "tfidf_logreg", "router") if k in ho and ho[k].get("accuracy") is not None},
              "Accuracy of each system on fictional invoices made by this project's generator; the router figure is the share of proposals that were right"),
        _item("Cause of a mismatch, shifted set", {k: pct(sh[k]["accuracy"]) for k in ("rules", "tfidf_logreg", "router") if k in sh and sh[k].get("accuracy") is not None},
              "Hand-written cases in different formats; expect lower than the held-out seeds"),
        _item("Spreadsheet column mapping", {k: pct(v["accuracy"]) for k, v in mapping["methods"].items()}, f"{mapping['layouts']} invented layouts, {mapping['fields']} fields; one layout is deliberately cryptic"),
        _item("Reverse-charge and import recognition", f"{pct(rcm['share_removed'])} of {rcm['planted']} planted rows; {rcm['ordinary_removed_wrongly']} ordinary rows wrongly removed", "On invented rows"),
        _item("Notice recompute", f"precision {pct(notice['precision'])}, recall {pct(notice['recall'])}; right month for {pct(notice['belongs_to_month_correct'])} of {notice['planted_cross_month_invoices']} cross-month invoices",
              "The reference is the same exact-key rule the portal uses, so this checks the arithmetic and attribution, not whether a real notice would agree"),
        _item("Chase message check", f"{draft['good_drafts_rejected']} of {draft['good_drafts']} good drafts rejected; every kind of deliberately damaged draft caught", "Tests the check, not any model's writing"),
    ]
    simulated = [
        _item("Supplier risk ranking (simulated filing feed)", {k: f"precision at 20 {pct(v['precision_at_20_by_risk'])}, AUC {v['auc']}" for k, v in best(chase).items()},
              f"Base rate to beat: {pct(chase['positive_rate'])}. The feed is invented (lag and gaps), so this says nothing about a real feed; the recency heuristic is below chance"),
        _item("Reading photographs of bills (simulated readers)", f"{pct(photo['review_rate_at_threshold'])} of invoices sent to review; {photo['wrong_fields_in_vision_alone']} of {photo['fields']} fields wrong without checks",
              "The readers are made-up error models, not a real vision model"),
        _item("Manual time per exception", f"{c['manual_baseline']['minutes_per_exception']:.1f} minutes", f"{c['manual_baseline']['state']}; {c['manual_baseline']['source']}"),
    ]
    return {"label": "Synthetic. Every figure here comes from fictional businesses and invented inputs.",
            "measured_on_synthetic_data": measured, "depends_on_simulated_inputs": simulated,
            "real_world": "None. No real taxpayer data, no real client and no figure from a real model run. The tenant models were not run on these evaluations.",
            "not_working_yet": not_working()}
