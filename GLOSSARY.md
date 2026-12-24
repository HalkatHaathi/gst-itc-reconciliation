# Glossary

Domain terms are defined in the source document (`.refs/doc.pdf`, Glossary section): ITC, GSTIN, GSTR-1, GSTR-2A, GSTR-2B, GSTR-3B, IFF, QRMP, IMS, RCM, ISD, DRC-01C, ASMT-10, Bill of Entry, ICEGATE, IRN, blocked credit, reversal. This file adds only the project's own terms.

| Term | Meaning |
|---|---|
| Tenant | One business using the system, with its own data, policy, users and model settings |
| Purchase register | The buyer's books export (Tally, ERP, Excel) of purchase invoices |
| Books-side record / Portal-side record | A purchase invoice from the register / an invoice line from GSTR-2B |
| Pair | A books-side record linked to a portal-side record by the matcher |
| Exception | A books-side or portal-side record with no clean pair |
| Cause class | One label from the cause taxonomy in spec 01 (for example `SUP_LATE_FILING`) |
| Ground truth | The true cause class the synthetic generator planted for a record |
| System 1 | Fast model that returns a typed decision with a calibrated probability (spec 10) |
| Typed decision | Choice (one of N options), Noul (yes/no) or Score (ordinal), each with a probability |
| Router | Policy that sends a decision to proposal, second opinion or human queue by confidence |
| Rule table | Effective-dated, source-linked rows holding changeable law values (deadlines, lists, rates) |
| Policy | A tenant's own rules for claiming ITC, layered under the law |
| Standard rule | A law value that is the same for every business, read from the official text and used before a CA checks it (ADR 0007) |
| Owner | The person running the business. May do everything the executive and the approver may, but not what only a CA may |
| Safe to claim | Credit the supplier reported, of the right tax type, still in time, on purchases the owner said are for the business, less supplier credit notes |
| Settle | Decide a bill that differs without changing it: carry it to next month, accept the lower amount, do not claim it, or say it is not ours (ADR 0008) |
| Carried bill | A bill an earlier month left over. It leaves the list by itself when the supplier reports it |
| Needs a second person | This person loaded or changed the month's data, so another owner or approver signs it |
| Auditor | A role that can open pages and download files but change nothing, optionally limited to chosen months (ADR 0009) |
| Reply link | A private link in a chase message where a supplier answers without signing in. It shows only that message's bills and stops after 30 days |
| Safe, stuck, lost | On the lender page: credit that can be claimed now, credit still waiting on something but not yet past its date, and credit that will not be claimed |
| Verification state | Standard rule, Verified, Unverified lead, Stale, Conflicting, Could not check, Needs CA |
| Manual-verification queue | The list of everything not Verified that a human must check |
| Leakage | ITC that is delayed or at risk of being lost, shown with its deadline |
| Evidence pack | The assembled invoices, payment proof, e-way bills and receipt records for a claim or notice |
| Shifted set | Evaluation data deliberately different in format from the training data |
