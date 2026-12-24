# 31: Deployment runbook

**What to build:** A runbook for deploying and operating the stack, tested by someone unfamiliar on a clean machine.

**Blocked by:**

- 11 Calibration and cycle-1 scorecard

**Status:** ready-for-agent

- [ ] A clean-machine run from the runbook finishes in under 30 minutes
- [x] Environment variables, secrets handling, backups, upgrade and rollback are covered
- [x] Monitoring covers cost caps, queue sizes and calibration drift

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `backend/RUNBOOK.md` (first run, environment variables, secrets, backups, upgrade, rollback, monitoring, turning models off, what is not done before real data). `backend/app/ops.py`: `GET /api/ops/status` (Approver or CA) and `PUT /api/ops/caps`; table `ops_setting`. `backend/tests/test_ops.py`.
- **Caps are enforced, not just shown:** a daily System 1 cost limit sends Jev decisions to the visible fallback with the reason; a daily call limit on a company's own model slots makes them refuse new calls. Days are UTC. Both audit-logged.
- **Monitoring** (status endpoint): model spend and calls against the limits, per-slot errors and tokens, System 1 routes, queue sizes (intake rows to review, match proposals pending, chase messages awaiting approval, notice replies not ready, notices due within 3 days), calibration (provisional, fitted for a different model version, or older than 30 days), rules awaiting a CA, and a plain alert list. Alert levels are defaults for when to look, not tuned.
- **Found by the clean-checkout run:** `.gitignore` excluded `.env.example` (pattern `.env.*`), so a fresh clone could not follow the first-run step. Fixed with `!.env.example`. The runbook's health check path was also wrong at first (`/health`, not `/api/health`).
- **Cold run, measured:** a copy made from only the files a clean checkout would contain (git's ignore rules applied), images rebuilt with no cache, a new compose project with no volumes: build 208 s, backend healthy at 217 s, frontend answering, full suite 477 passed, finished at 329 s (about 5.5 minutes). Ports were changed in the copy only, to avoid clashing with the running stack. The copy was torn down afterwards.

## Not met

- [ ] A clean-machine run from the runbook finishes in under 30 minutes. The measured cold run is well under, but it was run by me, on a machine that already has Docker and the base images (postgres, qdrant, python, node) cached. It is not someone unfamiliar on a clean machine, and a first pull of base images over a slow link is not included. Left unticked until the owner or another person follows the runbook on a different machine and records the time.

## Known limits

- No page for the status; it is an endpoint only. No automatic alerting (email, chat): the alerts are shown when someone looks.
- The backup and restore commands were written and the dump command is covered by the runbook text, but a full restore drill was not run on this data. Qdrant is rebuilt by reindexing, not backed up.
- The stack is dev-grade (dev passwords, seeded accounts, no TLS); the runbook says so and lists what real data would need.
