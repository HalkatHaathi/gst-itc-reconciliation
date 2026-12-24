# 06 Notice and evidence pack

Status: draft. Conventions: see [README](README.md).

## Purpose and gap
Two gaps named by the tax lawyer and the doc: excess-ITC notices are often caused by an invoice from an earlier month, yet no software shows this; and defending a claim needs receipt and payment evidence that no listed tool assembles. Reply windows are short (DRC-01C: 7 days).

Gaps closed: DRC-01C and scrutiny notices, multi-month recomputation, cancelled-supplier disputes (Gargo Traders and McLeod Russel style), receipt evidence (Section 16(2)(b)), payment evidence (Rule 37), time pressure.

## Inputs and outputs
- In: a notice (typed or scanned, via 09) or a selected month and head; all prior months of data (02, 03); payments, bank lines, e-way bills, lorry receipts, goods receipt notes; the rule table and policy (08).
- Out: a **reconciliation across months** that recomputes ITC claimed versus 2B, names each invoice that explains the difference with the month it belonged to, a **draft reply** with citations, and an **evidence pack** (an indexed folder of exhibits per invoice, with a gap list of what is missing).

## AI versus deterministic
| Step | Who |
|---|---|
| Parse the notice: type, period, amounts, deadline | Vision or strong model, structured output; verified field by field against the notice text |
| Recompute differences across months | Rules (all arithmetic) |
| Link each difference to an invoice and an earlier month | Rules plus the explainer causes from 03 |
| Draft the narrative reply | Strong model, citing only recomputed numbers and corpus chunks |
| Decide what exhibits suffice | Human (CA); the system lists what exists and what is missing |

## Evidence pack
Per invoice: tax invoice, GSTR-2B row, payment (bank line, mode), e-way bill or delivery proof, receipt record, supplier status at the time. Each exhibit has a source and a state; evidence found by fuzzy join is an **Unverified lead** until linked by a human.

## Data model
`notice(tenant, type, period, deadline, amounts, scan_ref)`, `recompute(notice_id, month, claimed, supported, delta)`, `reply_draft(notice_id, text, citations[], state)`, `exhibit(invoice_id, kind, ref, linked_by, state)`.

## Verification states
Every number in the draft traces to a recompute row. Every legal citation resolves in the corpus with its as-of date. Anything else is flagged and the draft cannot be marked ready.

## Human gate
Only the CA (or Approver) can mark a reply ready; the system does not file, upload or send. A countdown shows days left to the deadline.

## Eval metrics and targets (placeholders)
- On synthetic notices with planted causes: share of the excess correctly attributed to the right invoices and months (precision and recall of the explaining set); zero arithmetic errors (unit-tested rules).
- Draft checks: every number matches the recompute table (automatic); every citation resolves (automatic); sample human rubric for tone and completeness.
- Evidence completeness: gap list matches the planted missing exhibits.
- Timing: draft and pack produced within minutes on the largest synthetic tenant.

## Failure modes
- Narrative overclaims a legal outcome: drafts state facts and cite, and never predict the result.
- Notice type outside the supported set: the system says unsupported and stops.
- Missing source months: gaps are listed, not guessed.

## Out of scope
Legal advice, filing, litigation routes, predicting outcomes, any statement that evidence is sufficient.

## Assumptions to verify
DRC-01C and Rule 88D mechanics and thresholds as currently in force; other notice formats (ASMT-10, DRC-01A); the evidence the CA actually expects.
