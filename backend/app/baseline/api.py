from fastapi import APIRouter, Depends

from ..audit import audit
from ..auth import User, current_user, require
from ..db import connect
from ..slots.llm import SlotUnavailable
from . import calibration, cycle1, llm_only, scorecard
from fastapi import HTTPException

router = APIRouter()


@router.get("/api/scorecard")
def get_scorecard(user: User = Depends(current_user)):
    """Baseline scores on synthetic held-out seeds. Not tenant data, so any signed-in user may read it."""
    return scorecard.run()


@router.get("/api/scorecard/cycle1")
def get_cycle1(user: User = Depends(current_user)):
    return cycle1.run()


@router.post("/api/calibration/apply")
def apply_calibration(n: int = 400, months: int = 6, user: User = Depends(require("approver", "ca"))):
    """Sets the cause head's thresholds from the calibration seeds and ties them to the model version they were fitted for."""
    fit = calibration.fit(n, months)
    with connect() as conn:
        before = conn.execute("select high::float as high, low::float as low, provisional, model_version from router_threshold where head = 'cause'").fetchone()
        conn.execute("update router_threshold set high = %s, low = %s, provisional = false, model_version = %s, calibrated_at = now(), set_by = %s, set_at = now() where head = 'cause'",
                     (round(fit["high"], 4), round(fit["low"], 4), fit["model_version"], user.id))
        after = {"high": round(fit["high"], 4), "low": round(fit["low"], 4), "provisional": False, "model_version": fit["model_version"]}
        audit(conn, user, "router.calibrate", "router_threshold", "cause", before, after)
    return after


@router.post("/api/scorecard/llm-only")
def run_llm_only(limit: int = 100, n: int = 400, months: int = 6, user: User = Depends(require("approver", "ca"))):
    """Scores this tenant's strong model with no System 1 behind it. Makes one model call per case, so it costs the tenant's own provider money."""
    with connect() as conn:
        try:
            return llm_only.run(conn, user.tenant_id, min(max(limit, 1), 500), n, months)
        except SlotUnavailable as e:
            raise HTTPException(409, str(e))


@router.get("/api/scorecard/llm-only")
def get_llm_only(user: User = Depends(current_user)):
    with connect() as conn:
        row = conn.execute("select result from llm_baseline where tenant_id = %s order by id desc limit 1", (user.tenant_id,)).fetchone()
    return row["result"] if row else None
