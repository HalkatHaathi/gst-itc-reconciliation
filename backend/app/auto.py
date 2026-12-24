"""What runs by itself after a company's bills change, so the results are waiting when a person looks. It only proposes; nothing is decided."""
import logging

from .eligibility.api import run_month
from .explain.run import explain_month

log = logging.getLogger(__name__)


def after_change(conn, user, period: str) -> None:
    month = conn.execute("select id, status from month where tenant_id = %s and period = %s", (user.tenant_id, period)).fetchone()
    if not month or month["status"] == "approved":
        return
    for step in (lambda: explain_month(conn, user.tenant_id, period, use_model=False), lambda: run_month(conn, user, month["id"])):
        try:
            with conn.transaction():  # a failed step must not undo the upload or decision that led here
                step()
        except Exception:
            log.exception("automatic check failed for company %s, %s", user.tenant_id, period)
