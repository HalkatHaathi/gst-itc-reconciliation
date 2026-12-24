# 03 Mismatch explainer and leakage finder

Status: draft. Conventions: see [README](README.md).

## Purpose and gap
The part the research says is hard and uncovered: for every exception, say **why** it does not reconcile and **what a human should do next**, with evidence. Plus the "MSMEs do not know they are losing credit" gap: show what is about to be lost and what the claim would trigger.

Gaps closed: all supplier-side, invoice-data, buyer-process and timing causes; IMS accept/reject/pending recommendation; carry-forward of unresolved items; Section 16(4) time bar; claiming from the register instead of 2B; Rule 88D / DRC-01C risk before filing.

## Inputs and outputs
- In: exceptions with features (02), supplier filing facts (simulated in the synthetic world), payment ledger, the rule table (08), tenant policy (08).
- Out per exception: `cause_class` (taxonomy in 01), calibrated probability, cited evidence (the features and rows used), recommended action, IMS recommendation (accept / reject / keep pending) with reasons, verification state, route taken.
- Out per tenant-month: a **leakage view** and a **pre-filing guard**.

## AI versus deterministic
| Step | Who |
|---|---|
| Compute features (delta, period gap, supplier status, ageing) | Rules |
| Pick the cause class | System 1 Choice head (10), options = taxonomy, includes `UNKNOWN` |
| Second opinion when mid-confidence | Strong model, structured output, must cite feature ids |
| Write the reason and next action in plain words | Strong model (or small, tenant choice), citing only supplied evidence |
| Deadline, interest and set-off arithmetic | Rules; never the model |

An explanation that cites a feature or row not in the supplied evidence is rejected automatically and the item goes to the human queue.

## Leakage finder (deterministic, narrated by the model)
- **Ageing:** unclaimed and unmatched ITC by age bucket against the Section 16(4) date from the rule table. The date ships as **Needs CA** until a CA confirms it, and the view says so.
- **Carry-forward ledger:** unresolved items carried month to month with a countdown.
- **Claim-versus-2B guard:** simulates the Rule 88D comparison before filing GSTR-3B: ITC the books would claim against what 2B supports, with the excess and the invoices causing it. This answers the "claim from register, adjust at annual return" practice as a visible risk.
- **IMS view:** which records will be deemed accepted on the 14th if untouched, and which credit notes cannot be kept pending.

## Data model
`explanation(exception_id, cause, p, route, evidence[], action, ims_rec, state, model_slot, tokens, latency_ms)`, `leakage_item(record_id, amount, due_date, bucket)`, `guard_run(month, claimed, supported, excess, invoices[])`.

## Verification states
Explanations are **Verified** only when the cause is determined by rules alone (for example exact duplicate). Model-proposed causes are proposals until a human confirms. Any rule-table value used while **Needs CA** puts the whole explanation in the manual-verification queue with that reason.

## Human gate
Accounts executive reviews proposals; Approver signs off IMS decisions. Nothing is accepted, rejected or filed by the system.

## Eval metrics and targets (placeholders, revised after the first baseline)
- Top-1 cause accuracy on held-out at least 85%; on shifted, reported without a target and compared to every rung of the baseline ladder.
- Selective accuracy at the chosen coverage (accuracy-versus-coverage curve); calibration error reported.
- Zero invented citations (hard fail).
- Abstention: `UNKNOWN` rate and precision of abstaining.
- Guard: excess detected within ₹1 on all synthetic months.
- Cost and latency per 1,000 exceptions by tier.

## Failure modes
- Overconfident wrong cause on a rare class: calibration plus per-class recall reported.
- Model parrots the supplier-late default: measure per-class confusion matrix; keep rare classes in the shifted set.
- Stale rule value: state is Needs CA or Stale, never silently used.
- Multi-cause records: primary plus secondary list, evaluated separately.

## Out of scope
Filing, rate or classification advice, tax interpretation, rupee-loss claims about real businesses.

## Assumptions to verify
Section 16(4) date and the Rule 88D thresholds (CA); how IMS treats credit notes (portal FAQ, confirm in 08); whether the early view of supplier filing exists legitimately (05 simulates it).
