"""For a schedule (cron): python -m app.freshness.cli TENANT_ID. The tenant's strong model slot, if enabled, drafts proposals. Polite fetching limits still apply."""
import sys

from ..db import connect
from . import monitor

if __name__ == "__main__":
    with connect() as conn:
        for r in monitor.run_all(conn, int(sys.argv[1])):
            print(r["status"], r["url"])
