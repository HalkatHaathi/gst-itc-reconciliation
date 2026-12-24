# 09: Explainer v1

**What to build:** For each exception the app shows the cause (System 1 over the taxonomy including an abstain class), its probability, the route taken, the evidence rows used and a recommended next action. Low confidence goes straight to the human queue.

**Blocked by:**

- 05 Probable-match tiers and review queue
- 06 Jev adapter
- 08 Baseline cause classifier and scorecard

**Status:** ready-for-agent

- [x] Evidence is a list of ids from the supplied features and rows
- [x] An explanation citing anything outside the supplied evidence is rejected automatically and queued for a human (test)
- [x] Provisional thresholds are config values, not code
- [x] A human can accept, edit or reject, audit-logged

**Spec:** see docs/specs/README.md for the piece this belongs to.

**Built (notes):**
- `backend/app/explain/`: `evidence.py` (supplied items under stable ids: books entry, portal rows, matching status, validity flags, each difference, proposal tier; no names or GSTINs), `router.py` (proposal / second opinion / human queue from probability, the abstain class and structural conflicts), `actions.py` (next step for each of the 28 causes and UNKNOWN), `run.py`, `api.py`. Page `/months/[id]/explanations`.
- Cause comes from `choose_cause` (Jev, single 29-option question). With no Jev key, or on any failure, the local TF-IDF + logistic regression model answers and the route shows **Local fallback** with the reason; the model name is stored on each row.
- Cut-offs are rows in `router_threshold` (cause: 0.60 low, 0.90 high), flagged provisional, editable by approver or CA with an audit event. Changing them changes routing (tested). Calibration (ticket 11) is meant to replace them.
- Every explanation stores its cited ids and the full supplied set. An id outside the supplied set, or an empty list, sends the item to the human queue with the reason and drops the invented id (tested with an injected bad selector).
- Accept, edit (new cause from the taxonomy and/or new next step) and reject by executive or approver: reviewer stored, audit event with before and after, final once decided (409), re-running keeps decided items.
- 126 backend tests pass; ran "Explain exceptions" and accepted one in the browser. Added a test-wide guard (`tests/conftest.py`) so no test can ever reach a real model provider.

**Known limits:**
- Nothing was run against real Jev, so the route "Jev" and the 29-option question are untested live (see ticket 6). On the demo month every explanation came from the local model.
- The cited evidence is chosen by code from the cause (a small table), not written by a model. So the invented-citation check proves the gate works and is the same gate ticket 13 will put in front of model-written citations; today it cannot fail in normal use.
- The local model is trained on synthetic data and its probabilities are not calibrated, so the high threshold of 0.90 means little yet. Mid-band items are routed to "needs second opinion" but nothing picks them up until ticket 13.
- Only three causes exist in the data, so most items get a proposal; the human queue is mostly empty on the demo month.
- The rule-conflict check covers only one structural fact (cause needs a portal record absent or present). No law values are involved.
- Explaining the month runs one model call per exception in a single request; fine at ~100 with the local fallback, slow with a real Jev at larger volumes. The first run per process trains the local model (a few seconds).
- Next steps are fixed texts, not narration (ticket 13). The `explanation` table has no verification-state column yet; proposals are shown as proposals until a person accepts.
