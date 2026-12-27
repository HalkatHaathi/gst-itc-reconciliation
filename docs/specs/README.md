# GST ITC Reconciliation: spec index and shared conventions

Status: draft, 2026-12-20. Source of the problem: `.refs/doc.pdf` ("GST ITC reconciliation: the problem end to end").

**What this is.** An AI-engineering and forward-deployed-engineer (FDE) showcase, not a market product. It shows an end-to-end path from a messy customer problem to a measured, human-supervised pipeline. It is built on synthetic data with known answers, and every result is labelled "synthetic".

**What it never does.** It does not file anything, does not decide what the law is, and does not send a message to a supplier without a human approving it.

## The eleven pieces

| # | Spec | One line |
|---|---|---|
| 01 | [Synthetic world and eval harness](01-synthetic-world-and-eval.md) | Messy books and GSTR-2B with ground-truth causes; scorecards |
| 02 | [Normalise and match](02-normalise-and-match.md) | Rules-only matching, human review queue for the leftovers |
| 03 | [Mismatch explainer and leakage finder](03-mismatch-explainer-and-leakage.md) | Why each invoice differs, what to do, what is about to be lost |
| 04 | [Eligibility checker](04-eligibility-checker.md) | Blocked, mixed-use, 180-day, RCM, imports, ISD |
| 05 | [Supplier alert and chase](05-supplier-alert-and-chase.md) | Early warning, risk, drafted chase messages |
| 06 | [Notice and evidence pack](06-notice-and-evidence.md) | DRC-01C style multi-month explanation, evidence assembly |
| 07 | [Review UI and audit trail](07-review-ui-and-audit.md) | Next.js app, roles, approval gates, audit log |
| 08 | [Knowledge and compliance layer](08-knowledge-and-compliance.md) | Law corpus, dated rule table, company policy, verification states |
| 09 | [Intake and OCR](09-intake-and-ocr.md) | Photos and PDFs of bills into the same record |
| 10 | [System 1 adapter](10-system1-adapter.md) | Typed calibrated decisions through the Jev API |
| 11 | [FDE wrapper](11-fde-wrapper.md) | Discovery brief, interview script, runbook, first two weeks |

## Build order

1. **Cycle 1:** 01, 02, 03, with a minimal 10 (the typed-decision client) and a minimal 07 (a read-only results view).
2. **Cycle 2:** 08, because 04, 05 and 06 depend on it.
3. **Cycle 3:** 04, 09, 05, 06. Order inside the cycle can change after cycle 1 results.
4. **Throughout:** 07 grows with each piece; 11 is written alongside, not at the end.

Each cycle gets its own implementation plan. Nothing is built from these specs until the plan for that cycle is approved.

## Shared conventions (every spec inherits these)

### Division of labour
Code does the law and the numbers. Models do language and messy judgement, always with cited evidence. A human decides.

| Tier | What it is | Used for |
|---|---|---|
| Rules | Deterministic code and the dated rule table (08) | Matching, law, arithmetic, deadlines |
| System 1 | Jev API through OpenRouter, typed Choice / Noul / Score heads (10) | Fast calibrated decisions: cause, expense category, RCM, field trust, supplier risk |
| Strong model | Tenant-configured LLM | Second opinion on uncertain System 1 cases; explainer and notice narration |
| Small model | Tenant-configured LLM | Drafts (supplier messages, summaries) |
| Vision model | Tenant-configured LLM with image input | OCR extraction (09) |

### Tenant-configured models
Jev is the only fixed model dependency (OpenRouter key, set by the deployer). The strong, small and vision slots are set per tenant: provider (Anthropic, OpenAI, OpenRouter or any OpenAI-compatible endpoint), API key, optional base URL, model name. Rules:
- Keys are encrypted at rest with a key from the environment, never logged, never returned by any API after saving, never shown to other tenants.
- A tenant-supplied base URL is checked against server-side request forgery: private and link-local addresses are refused unless a development flag is set.
- On save, a capability check calls the model once: structured output for strong and small, image input for vision. A failing slot cannot be enabled.
- The embedder is set by the deployer, not per tenant. The default is local. With `EMBEDDER=bge-m3-openrouter`, policy documents and searches go to OpenRouter (zero-retention providers only). Otherwise tenant text is not sent to any provider the tenant did not choose, except Jev for typed decisions.

### Verification states
Every fact, citation and recommendation carries one: **Verified**, **Unverified lead**, **Stale**, **Conflicting**, **Could not check**, **Needs CA**. Anything not Verified is shown with its reason and appears in the manual-verification queue (07, 08). A human outcome is written back with name and date.

### Roles
**Accounts executive** (reviews proposals, chases suppliers), **Approver** (signs off IMS decisions and the claim), **CA** (owns Needs CA queue and rule changes). Every action is audit-logged with who and when.

### Routing policy
Calibrated probability at or above the high threshold, and no rule conflict: proposal (a human still approves). Between thresholds: strong-model second opinion. Below the low threshold: straight to the human queue. Thresholds come from held-out calibration (10), not from guesses.

### Honest evaluation
Train and tune on synthetic data; report on a separate shifted set (hand-written cases and Reddit-style patterns in different formats). Baseline ladder in every scorecard: rules only, TF-IDF plus logistic regression, System 1, LLM only, router. State where each wins and loses. Time and rupee savings are always labelled "simulated".

### Stack
Python backend (FastAPI), Postgres for app data, rule table and audit log, Qdrant for vectors (hybrid dense plus sparse, loopback with key), bge-m3 embeddings run locally, Next.js with Tailwind frontend, one `docker compose up`.

### Facts that are not settled
Four items need a CA before anything relies on them; they ship as **Needs CA**: the Section 16(4) deadline, the current Section 17(5) list, post-September-2025 rates, ITC locking in GSTR-3B. Also unconfirmed: how GSTR-2A data could be obtained legitimately for the early alert (05 simulates it), and Jev's limits (the request and response format is now documented in 10; maximum options, rate limits and calibration quality are not stated and are tested).
