# 10 System 1 adapter

Status: draft. Conventions: see [README](README.md).

## Purpose and gap
Fast structured decisions should not need a long generated answer. The research (see below) defines System 1 models as ones that map input to a bounded decision with a calibrated probability in one pass. The project uses Jev through OpenRouter for this; it does not train a model. This piece is the thin, honest wrapper: typed calls, our own calibration check, a router, and a fallback.

Why not just use an LLM: typed output and a usable probability, lower cost and latency per decision (vendor-reported; we measure our own), and a clean place to show routing and abstention.

## Inputs and outputs
- In: a decision request: `kind` (Choice, Noul or Score), the serialised state, the option list, the calling spec and the item id.
- Out: the chosen option or answer, a probability, a latency and cost record, and the route.

## Heads used
| Head | Used by |
|---|---|
| Choice | 03 cause class; 04 expense category |
| Noul (yes/no with probability) | 04 RCM applicable; 09 field trust; 02 optional leftover-pair ranking |
| Score (ordinal) | 05 supplier risk |

## API contract (from the OpenRouter pages for `typesafe/jev-1.13` and the Decisions guide)
- `POST https://openrouter.ai/api/v1/decisions`, bearer OpenRouter key, JSON body.
- Request: `model` (pinned to `typesafe/jev-1.13`), `state` (string, object, or an array that can include `image_url` parts), and `questions`: an object keyed by question id, each with `type` (`noul`, `choice` or `score`), `instructions`, and `criteria`.
  - `noul`: criteria `{ "true": "...", "false": "..." }`.
  - `choice`: criteria is an object of option key to description.
  - `score`: criteria is an array of level descriptions, best to worst.
- **The model is zero-shot.** Options and their meaning are described in the request, so there is no training step and the quality of each criteria description matters. The cause taxonomy (01) therefore needs a short, unambiguous description per class, versioned with the code and covered by the eval (try wording variants and report the spread).
- Response: `answers` keyed by question id. `noul` gives a probability; `choice` gives the winning key and a probability per option; `score` gives a value plus a probability per level. A `confidence` field is returned but its computation is not documented, so the router does **not** use it; it uses the probabilities and the calibration we fit. An answer can also be `{"type":"refusal"}`; that routes to the human queue.
- Several questions can go in one call and are billed and fail together. Use this to ask related questions about one item at once (for example cause class and RCM) and to keep cost down.
- Image input works in the documented example, so the 09 field-trust call can include the image crop.
- Errors: 400 malformed, 401 bad key, 402 no credits, 403 spend limit or blocked, 404 unknown model, 429 rate limited (retry with backoff), 502 upstream (not billed). 402, 403, 404 and exhausted 429 retries trigger the fallback; 400 is a bug and is logged.
- Price shown on the page: $0.042 per million input tokens, nothing for output. Not available through EU in-region routing (matters for any tenant with residency rules).

## Router
```
p >= high and no rule conflict  -> proposal (human still approves)
low <= p < high                 -> strong-model second opinion, then proposal or human
p < low or UNKNOWN              -> human queue (Needs CA or review)
```
`high` and `low` are set per head from held-out calibration (reliability curve, temperature scaling or Platt scaling on the vendor probability, expected calibration error). Re-calibrate when the model version changes.

## Fallback
If Jev is unreachable, over budget or returns an invalid shape, the router uses the local baseline (rules plus TF-IDF and logistic regression) and marks the route `fallback`. The UI shows it. No silent degradation.

## Configuration and secrets
Jev uses the deployer's OpenRouter key from the environment; it is not tenant-configurable. A per-tenant switch can turn System 1 off (rules and strong model only). The strong, small and vision models are tenant-configured (README).

## Data model
`decision_call(id, tenant, spec, kind, model_version, request_hash, answer, p, latency_ms, cost, route, fallback)`, `calibration(head, model_version, temperature, ece, thresholds_json, fitted_on)`.

## Verification states
A System 1 answer is a proposal. The router's route and the calibration version are stored so any result can be reproduced and challenged.

## Human gate
Same as the calling spec. This piece never acts.

## Eval metrics and targets (placeholders)
- Per head: accuracy, expected calibration error (target to be set after the first run), accuracy-versus-coverage curve, latency and cost per 1,000 decisions.
- The comparison table the README requires: rules, TF-IDF plus logistic regression, System 1, strong LLM, router.
- Honest finding on whether System 1 beats a plain TF-IDF baseline on the shifted set; if not, say so.

## Failure modes
- Vendor changes the model version: calibration pinned to a version; a version change blocks the high-confidence route until recalibrated.
- Overconfident on out-of-distribution input: shifted-set reporting and a lower `high` threshold.
- Vendor outage or price change: fallback; cost counters per day with a hard cap.
- Sensitive text sent to a third party: the settings screen states that decision text goes to Jev through OpenRouter; tenants can switch it off.

## Out of scope
Training or fine-tuning a System 1 model, JEPA-style models, any use of Jev for free-form generation.

## Assumptions to verify
Not stated in the docs read: rate limits, maximum options per choice question (we need 28 classes, so test it, and if it fails use a two-stage choice: branch first, then class within the branch), maximum input size, maximum questions per call, how `confidence` is computed, and any calibration evidence beyond the vendor's "calibrated" wording. The score range (0 to levels minus 1) and the modality list come from a summary of the guide, not the page text. The guide's own examples use `jev-1.14`; this project pins `jev-1.13` and re-checks before changing.

## Research notes
- Definition and examples: the Hitchhiker's Guide to System 1 Models (arXiv 2610.33775): decisions as bounded structured outputs, Choice, Score and Noul heads, calibration as an objective. Vendor claims on speed and cost have no independent benchmark in that paper.
- JeVLM (arXiv 2612.04177) is a different thing: an inference-time method mixing fast gate decisions with chain-of-thought in a frozen VLM; not used here.
