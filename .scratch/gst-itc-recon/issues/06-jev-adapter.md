# 06: Jev adapter

**What to build:** A typed-decision client for the Jev Decisions endpoint (Choice, Noul, Score) with several questions per call, a call log, and a visible fallback to the local baseline.

**Blocked by:**

- 01 Walking skeleton

**Status:** ready-for-agent

- [x] Model is pinned to jev-1.13 and the key comes from the environment
- [x] Each call logs latency, cost, route and model version
- [x] 402, 403, 404 and exhausted 429 retries use the fallback and mark the route as fallback; 400 is logged as a bug; a refusal goes to the human queue
- [x] A test records whether a 28-option choice question works; if not, a two-stage branch-then-class form is built. Probe run live on 2026-12-20 with one invented example: status 200, the response fields match the assumed shape (`answers.cause` with `choice`, `confidence`, `probabilities`, `type`), 29 options scored, correct answer at p 0.99. The single 28-option form works, so two-stage stays off. One example is not an accuracy test.
- [x] A per-tenant switch turns System 1 off
- [x] The settings screen says decision text goes to Jev through OpenRouter

**Spec:** see docs/specs/README.md for the piece this belongs to.

**Built (notes):**
- `backend/app/system1/`: `client.py` (one `decide()` call: several typed questions per request, pinned `typesafe/jev-1.13`, key from `OPENROUTER_API_KEY`), `taxonomy.py` (the 28 causes as zero-shot criteria, wording v1, plus single-stage and two-stage `choose_cause`), `api.py` (switch, call log), `probe.py` (live check).
- Routes, always stored and shown: `system1`, `fallback` (402, 403, 404, 429 after 3 retries, 502 after retries, network failure, bad reply shape, no key), `human` (a refusal), `error` (400, flagged `bug`, no fallback), `off` (tenant switch). The default fallback abstains with UNKNOWN so the item goes to a person; the real local baseline (rules plus TF-IDF) plugs in through the `fallback` argument in the ticket that builds it.
- 401 (bad key) is treated like the other deployment faults: visible fallback. The ticket did not say; change it if you prefer an error.
- The call log stores a request hash, latency, route, model version, status, and cost, never the request text. Cost uses the published $0.042 per million input tokens; it is an estimate when the reply carries no token count.
- Settings page: states that decision text goes to Jev through OpenRouter, switch for approver and CA (audited), recent calls table. 82 backend tests pass; the switch was checked by hand in the browser.

**Not verified, and why:**
- I never see your OpenRouter key, so nothing here has run against the real endpoint. The tests use a mocked server built from the documented contract. The reply field names (`probabilities`, `probability`, `{"type":"refusal"}`) are my reading of it; a different real shape would be caught as "invalid shape" and fall back, not crash.
- **The 28-option question is unanswered.** Run `docker-compose run --rm backend python -m app.system1.probe` once with the key in `.env`; it prints whether the single 29-option form parsed and what the reply keys were. If it fails, set `JEV_CHOICE_MODE=two_stage` (built and unit tested). Tick the box after that.
- Rate limits, input size and the questions-per-call maximum remain unknown.
