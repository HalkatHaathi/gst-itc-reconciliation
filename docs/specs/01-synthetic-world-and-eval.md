# 01 Synthetic world and eval harness

Status: draft. Conventions: see [README](README.md).

## Purpose and gap
No real taxpayer data is available, and the research doc found no reliable measurement of time, mismatch rate or rupees lost. This piece builds fictional businesses whose books and GSTR-2B disagree in known ways, so every later piece can be scored against ground truth. It also supplies the simulated manual baseline that "time saved" is measured against.

Gaps closed: messy invoice numbers, payment date entered as invoice date, bulk journal entries, partial numbers (Reddit threads, ICAI); all 17 causes in the cause tree; no baseline to beat.

## Inputs and outputs
- In: a scenario config (business profile, months, volume, cause mix, seed).
- Out per tenant-month: a purchase register (CSV and Tally-style export), a GSTR-2B file in the portal's public JSON structure, IMS list, payment ledger, e-way bill and receipt records, bank statement lines, and a **truth file** mapping every record to its cause class and correct action.
- Out of the harness: a scorecard per piece (accuracy, calibration, coverage, cost, latency) against the baseline ladder.

## Cause taxonomy (the label set used by every spec)
28 classes plus two outcomes. Branch letters match the doc's cause tree; `*` marks causes the doc classes as outside the buyer's control.

| Branch | Class ids |
|---|---|
| Supplier* | `SUP_LATE_FILING`, `SUP_QRMP_NO_IFF`, `SUP_CANCELLED`, `SUP_B2C_MISREPORT`, `SUP_TAX_UNPAID`, `SUP_NO_IRN` |
| Invoice data* | `INV_WRONG_GSTIN`, `INV_NUMBER_FORMAT`, `INV_DUPLICATE`, `INV_VALUE_DIFF` |
| Buyer process | `BUY_MANUAL_ENTRY`, `BUY_PARTIAL_INVNO`, `BUY_LATE_BOOKING`, `BUY_PAYDATE_AS_INVDATE`, `BUY_BULK_JOURNAL` |
| Timing | `TIM_MONTH_END_NEXT`, `TIM_ICEGATE_DATE`*, `TIM_16_4_LAPSED`, `TIM_PERIOD_MISMATCH` |
| Eligibility | `ELG_BLOCKED_17_5`, `ELG_MIXED_USE`, `ELG_180_DAY`, `ELG_RCM`, `ELG_IMPORT`, `ELG_ISD_BRANCH`, `ELG_ECOM_NO_GSTIN` |
| Portal | `PRT_IMS_DEEMED_ACCEPT`, `PRT_CREDIT_NOTE_FORCED` |
| Outcomes | `MATCHED_OK`, `UNKNOWN` (the abstain class) |

A record can have one primary cause and a list of secondary causes. The taxonomy is a draft for the owner to review before generation starts.

## AI and deterministic
- Deterministic: amounts, dates, GSTINs (valid checksum), ground-truth labels, the cause planting logic, all seeds.
- Model (small tier): realistic surface detail only, such as vendor names, Indian-style expense narrations and the hand-written messy invoice numbers. A model never decides a label. Generated text is cached by seed so a run is repeatable.

## Data model
`tenant`, `scenario`, `month`, `book_record`, `portal_record`, `ims_action`, `payment`, `eway_bill`, `receipt`, `truth(record_id, primary_cause, secondary_causes[], correct_action)`, `scorecard(run_id, piece, metric, value, baseline_ladder_json)`.

## Fictional tenants (3)
1. Trader on Tally: about 800 purchase bills a month, high invoice-number mess, some photo-only bills.
2. Manufacturer: imports (Bill of Entry), RCM on freight and legal, capital goods, mixed-use inputs.
3. Two-state services firm: branches as distinct persons, ISD distribution, e-commerce purchases, some composition-dealer suppliers.

Six months each; 800 to 2,000 invoices a month. One scenario file can raise the volume to 30,000 to test the scale claim.

## Evaluation sets
- **Train:** scenarios generated with seeds A.
- **Held-out:** same generator, different seeds, used for calibration thresholds.
- **Shifted:** hand-written cases and Reddit-style patterns in formats the generator does not produce, labelled by hand. Small (a few hundred) and treated as the headline number.

## Baseline ladder
Rules only; TF-IDF plus logistic regression; System 1; strong LLM only; router. Plus a **simulated manual baseline**: minutes per exception, taken from the doc's anecdotal figures and labelled as assumptions, so "time saved" is always "simulated".

## Verification states
Not applicable to generated data. The harness itself marks the doc's anecdotal inputs (45 minutes per client, 25 of 800 bills unmatched) as **Unverified lead**.

## Human gate
The owner reviews the taxonomy and the first generated sample before any model is scored against it.

## Eval metrics and targets (placeholders until the first baseline run)
- Generator: planted-cause coverage 100% (every class appears in every tenant over six months); every GSTIN passes checksum; seed reproducibility byte-identical.
- Harness: scorecard reproducible from seed; confidence intervals reported.
- Targets for downstream pieces live in their own specs.

## Failure modes
- Generator too clean: shifted set exists to catch this; report the gap between held-out and shifted.
- Models learn the generator's quirks: vary templates by seed; keep the shifted set unseen by any prompt or training.
- Label leakage: truth file is never read by pipeline code, only by the scorer.

## Out of scope
Real taxpayer data; scraping any real GSTIN data; claiming real-world accuracy.

## Assumptions to verify
GSTR-2B JSON field names from the public schema (checked when the generator is built); anecdotal baseline figures; whether the taxonomy needs more Portal classes.
