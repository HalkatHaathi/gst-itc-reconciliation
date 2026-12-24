# 05 Supplier alert and chase

Status: draft. Conventions: see [README](README.md).

## Purpose and gap
The research found chasing suppliers is the step that eats the time and has no tool-side fix; many CA firms do not do it (billed separately), so it fits the SME accounts team. A practitioner also proposed an early warning: upload purchases on the 31st, and by the 8th or 9th know which suppliers have not filed GSTR-1, instead of waiting for the 14th.

Gaps closed: late GSTR-1 and IFF, quarterly filers without IFF, B2C misreporting, cancelled or non-existent suppliers, supplier tax unpaid, missing e-invoice (IRN), e-way bill mismatch, wrong GSTIN correction requests, repeat late filers.

## Inputs and outputs
- In: purchase register, the supplier master, supplier filing history, GSTR-2B and the IMS list, tenant policy (08).
- Out: a monthly **chase list** ranked by ITC at stake and risk, a **supplier risk score** with reasons, and **drafted messages** per supplier. Nothing is sent by the system.

## Data availability (important)
How an early view of supplier filing can be obtained legitimately is unchecked. In this project the synthetic world supplies a simulated supplier-filing feed with a stated lag and gaps. Every early-alert result is shown with the state **Could not check** for the live path and **Unverified lead** for simulated inputs. If a legitimate source is confirmed later, the feed is swapped without changing the rest.

## AI versus deterministic
| Step | Who |
|---|---|
| Which invoices are not yet reported, and the day-of-month window | Rules |
| Supplier risk score (late filer history, cancelled status, share of unreported, repeat offender) | System 1 Score head (10), calibrated; a rules-only score is the baseline |
| E-invoice and e-way bill flags: invoice above the threshold but no IRN or e-way evidence | Rules |
| Draft the message, in the tenant's tone and language (English or Hindi) | Small model |
| Decide to send | Human |

## Features
- **Cadence:** pull on the 14th, follow up on the 15th, defer on the 18th, as the Reddit practice suggests; each step is a tenant policy value, not code.
- **Ask types:** file GSTR-1, use IFF, correct B2C to B2B, fix GSTIN, issue IRN, fix value. The message names the exact invoices and amounts.
- **Do-not-chase list:** composition suppliers, RCM suppliers and imports are never chased.
- **Message log:** each draft, edit, approval and send is recorded.

## Data model
`supplier(gstin, status, filing_freq, risk_score, risk_reasons[])`, `chase_item(tenant, month, supplier, invoices[], at_stake, ask_type, state)`, `message(chase_item, draft, edited_by, approved_by, sent_at, channel)`.

## Verification states
Supplier status (active, cancelled) is **Verified** only against a confirmed source; otherwise **Could not check**. Risk scores are proposals.

## Human gate
Accounts executive edits and approves each message; sending goes through the tenant's own channel (copy to email or messaging; the project does not send in v1). Approval is logged.

## Eval metrics and targets (placeholders)
- Risk ranking: ordering quality against planted late-filer truth (rank correlation, top-k hit rate) versus a rules-only score and a simple recency heuristic.
- Chase list: recall of invoices that did turn out missing from 2B; precision of the first 20 suppliers.
- Draft quality: a small rubric (names the exact invoices, correct ask type, no invented facts, correct language) scored automatically on facts and by sample human review on tone.
- Zero messages generated for do-not-chase suppliers.

## Failure modes
- False accusations: message wording never states a supplier defaulted unless a verified source says so.
- Simulated feed mistaken for real: shown on every screen and in exports.
- Privacy: messages contain only invoice numbers and amounts the tenant already shares with the supplier.

## Out of scope
Sending messages, negotiating, legal notices, any contact with the GST portal.

## Assumptions to verify
Legitimate access path for supplier filing status (CA and platform terms); the e-invoice turnover threshold in force; whether polite-reminder templates reduce late filing (unknown, not claimed).
