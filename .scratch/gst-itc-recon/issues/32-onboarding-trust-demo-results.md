# 32: Onboarding, trust note, demo and results page

**What to build:** The engagement story in one place: an onboarding runbook, a trust and safety note, a ten-minute demo script, a results page and a first-two-weeks-at-a-client plan.

**Blocked by:**

- 13 Second opinion and narration
- 17 Tenant policy layer
- 28 Notice parsing and reply draft

**Status:** ready-for-agent

- [x] The demo follows one photographed invoice to a signed decision, then one notice to a draft reply, on the synthetic tenant without manual fixes
- [x] The trust note says what data goes to which provider and how to turn each model off
- [x] The results page separates measured from simulated figures and lists where it does not work yet
- [x] The two-week plan covers shadowing, collecting a month of real exports under an agreement, measuring the manual baseline, parallel running and comparing to the CA's decisions

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `backend/engagement/`: `trust-note.md`, `demo-script.md`, `onboarding-runbook.md`, `two-week-plan.md`. The discovery brief and script (ticket 30) and `backend/RUNBOOK.md` (31) complete spec 11's deliverables. `backend/app/results.py` (`GET /api/results`) and the page `/results`; linked from the home page.
- **Demo:** `tests/test_demo.py` runs the ten-minute script's steps through the real endpoints with no database edits in between: photo upload, review beside the image and confirm, matching, explanation, a person's signed decision, a notice read from its text, recompute across months, evidence pack with a gap and a linked exhibit, a draft reply that passes its checks, marked ready by a CA. The picture reader is a stand-in, so the test shows the flow, not a real vision model.
- **Trust note:** one row per feature saying who sees what and how to turn it off (Jev, strong, small, vision, embeddings, official fetches). It states what is easy to miss: the whole bill photo goes to the company's vision provider, and a chase message includes the supplier's name.
- **Results page:** three blocks. Measured on synthetic data (cause accuracy on held-out and shifted sets, column mapping, reverse charge and import recognition, notice recompute, chase message check); depends on simulated inputs (supplier risk ranking on the simulated feed, picture reading with made-up readers, the made-up manual time); real-world results: none. Then every Not run, Not built, Limit, Needs CA and Needs owner item from the open-items register, so the list cannot drift from the register (a test compares the counts).
- Checked in the browser pane: the results page renders with the three blocks and 52 listed items. (The pane's `localhost` pointed at another app; `127.0.0.1` is this stack.)

## Known limits

- Documents say "Not reviewed"; they are drafts for the owner and a CA. Onboarding times are estimates. The demo has not been rehearsed with a real vision model.
- The results page recomputes on each load and has no cache; System 1 and tenant-model rows are absent because those were not run.
