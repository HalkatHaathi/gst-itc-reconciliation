# 13: Second opinion and narration

**What to build:** Mid-confidence exceptions get a strong-model second opinion, and the reason and next action are written in plain words by the tenant's chosen model. The scorecard gains an LLM-only rung.

**Blocked by:**

- 09 Explainer v1
- 12 Tenant model settings
- 11 Calibration and cycle-1 scorecard

**Status:** ready-for-agent

- [x] The second opinion returns structured output that cites feature ids
- [x] An invented citation is a hard failure (automated)
- [x] Cost and latency per route are reported
- [x] The LLM-only baseline is added to the scorecard with the other rungs

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `explain/second.py`: second opinion (strong slot) and narration (small slot, else strong). Both must cite only supplied evidence ids, and every number of two or more digits in the text they write must appear in the evidence; either failure drops the answer. A bad second opinion sends the item to a person and counts in `invented_citations`; a bad narration is dropped and the fixed action text stays.
- Policy: a mid-confidence item whose strong-model answer agrees moves to proposal; disagreement, an unusable or invented answer, or a provider failure goes to a person; no enabled strong slot leaves it in the second-opinion queue as before.
- `GET /api/route-stats` (and a Settings table): calls, average latency, tokens and cost per route. `baseline/llm_only.py` with `POST/GET /api/scorecard/llm-only`: the tenant's strong model alone, a held-out sample plus all 56 shifted cases, stored per tenant and shown on the scorecard.
- 184 tests pass, all with a stand-in provider.

## Known limits

- **Never run against a real strong or small model.** Prompts, the JSON reply format and the number check are untested against real output; real models may format numbers or ids in ways the check rejects, which fails safe to a person.
- Slot calls report tokens but not money; only System 1 has a cost estimate.
- The LLM-only run is explicit and costs the tenant's provider one call per case (about 156 by default); there is no budget cap beyond `limit` (max 500).
- The number check ignores one-digit numbers and cannot catch a wrong word, only a wrong figure or id.
