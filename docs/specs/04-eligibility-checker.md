# 04 Eligibility checker

Status: draft. Conventions: see [README](README.md).

## Purpose and gap
A match only proves the supplier reported the invoice. Whether the buyer may claim it is a separate question the portal does not answer, and none of the surveyed tools list it. This piece flags, per invoice, what changes the claim after matching, and keeps the false positives (imports, RCM) out of the "unmatched" list.

Gaps closed: blocked credit (17(5)), mixed use (Rules 42, 43), 180-day non-payment (Rule 37), reverse charge, imports, branches and ISD, e-commerce purchases without GSTIN, composition and unregistered scope, supplier tax unpaid (Rule 37A).

## Inputs and outputs
- In: matched and unmatched records (02), ledger and narration text, vendor master, payment history and ageing, import (Bill of Entry) and RCM records, branch master, tenant policy and the rule table (08).
- Out per invoice: eligibility result (eligible, blocked, reverse, partly eligible, outside 2B by design) with the rule applied, the amount, the citation, state, and the tenant-policy rule that interacted.
- Out per month: a reversal and reclaim worksheet (Rule 37, 37A, 42, 43) and the RCM and import lists, labelled as working papers.

## AI versus deterministic
| Step | Who |
|---|---|
| Map ledger and narration to a 17(5) or Rule 42/43 category | System 1 Choice (10) over a fixed category list, with `NONE` and `UNKNOWN` |
| Is RCM applicable for this supply | System 1 Noul (10) for the narration; the notified-services list itself is in the rule table |
| Apply the rule, compute the reversal, the 180-day clock, the 60-month capital goods spread | Rules, reading the rule table; never the model |
| Retrieve the citation for the category | Retrieval over the law corpus (08); every citation must resolve |
| Explain in words | Strong or small model, tenant choice, evidence only |

## Specifics
- **Blocked list:** from the rule table. It ships **Needs CA**; every result that uses it carries that state until a CA confirms.
- **Mixed use:** Rule 42 (inputs and input services) and Rule 43 (capital goods over 60 months) ratios come from tenant inputs (exempt turnover, non-business use); reported to the GSTR-3B Table 4(B)(1) layout as a working paper only.
- **180-day:** payment ageing joins payments to invoices; reverse and re-claim on payment. Payment evidence from bank lines is an **Unverified lead** until a human links it.
- **Imports:** IGST on the Bill of Entry month, using the ICEGATE reference date from the portal Part D; shown as expected even if absent from 2B.
- **RCM:** notified supplies listed in the rule table; the buyer pays tax in cash first; self-invoice and payment voucher noted. Section 9(4) is narrow today (residential real estate promoters) per the doc; the rule table encodes that scope, not the older general rule.
- **Branches:** distinct persons; common services through an ISD from 1 April 2025; CGST and SGST only within the state, IGST across states.
- **E-commerce:** invoices with no buyer GSTIN are flagged as no-credit, with a prompt to fix the account setup.
- **Composition and unregistered buyers:** the system refuses to produce a reconciliation and explains why.

## Data model
`expense_category_map(tenant, ledger, category, source[policy|model|human])`, `eligibility_result(invoice_id, outcome, rule_id, amount, state, citations[])`, `reversal_line(invoice_id, rule, amount, due, reclaim_when)`.

## Verification states
Law values come from the rule table with the state of the row: Verified, Needs CA or Stale. A model-proposed category is a proposal until policy or a human fixes it in the tenant map; confirmed mappings are reused.

## Human gate
Accounts executive confirms category mappings; Approver signs the monthly eligibility worksheet; CA resolves Needs CA rows. Judgement on use and law stays with the CA.

## Eval metrics and targets (placeholders)
- Category accuracy and calibration on held-out and shifted narrations (including Hindi-English and abbreviations).
- Rule application correctness against hand-computed answers: 100% on arithmetic cases (a unit-test suite, not a model metric).
- False-positive removal: share of imports and RCM no longer listed as unmatched.
- Citation resolution: 100%.
- Baseline ladder includes a keyword map and TF-IDF classifier.

## Failure modes
- Ledger names reused for different uses (for example "Repairs"): category stays a proposal; policy mapping wins.
- Rate or list changes: effective dates in the rule table; results state the as-of date.
- Over-flagging blocked credit: report precision per category.

## Out of scope
Tax interpretation and advice, rate classification, anything under CA judgement (use of an asset, apportionment inputs).

## Assumptions to verify
The Section 17(5) list and exceptions, post-September-2025 rates, the sponsorship RCM change (from 16 January 2025), whether Rule 37A applies as described, and ISD mechanics (all CA).
