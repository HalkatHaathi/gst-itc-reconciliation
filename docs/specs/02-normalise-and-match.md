# 02 Normalise and match

Status: draft. Conventions: see [README](README.md).

## Purpose and gap
Match purchase-register records to GSTR-2B records. The research says matching is largely solved for clean data and that "AI matching" is distrusted at scale (30,000+ entries), so this piece is rules-only and exists mainly to feed the explainer clean pairs and honest exceptions. Messy books are the hard case.

Gaps closed: wrong GSTIN, invoice number format and duplicates, partial invoice numbers, manual entry errors, the Tally five-status vocabulary, scale.

## Inputs and outputs
- In: normalised book records and portal records (from CSV/Tally export, JSON, or intake in 09).
- Out: pairs with a match tier and score; five Tally-style statuses per record (reconciled, mismatched, only in books, only on portal, mismatch in return period); an exception list with the features the explainer needs.

## Deterministic only
1. **Normalise** GSTIN (uppercase, trim, checksum), invoice number (the portal's 16-character rule: letters, digits, hyphen, slash; strip leading zeros, separators and the financial-year prefix variants), dates, amounts (paise rounding), tax heads.
2. **Match tiers:** exact on GSTIN + number + value; then probable-match rules (ignore leading zeros, slashes and hyphens, FY prefix variants like `25-26/xyz`, `2526/xyz`, `xyz/25-26`); then value-and-date proximity within a configurable tolerance; then GSTIN-fixing candidates (one-character edits that pass checksum).
3. **Duplicates:** detect same GSTIN + number twice on either side; never auto-merge.
4. Pairs below the auto-accept tier go to a **human review queue**; nothing below exact is final without a human.

No model sits in the matching path. Optional: a System 1 Noul call may rank leftover ambiguous candidates (10), proposal only, and it is a separate switch, off by default.

## Data model
`normalised_record(source, raw, norm_gstin, norm_invno, date, taxable, igst, cgst, sgst, period)`, `pair(book_id, portal_id, tier, score, reviewed_by)`, `exception(record_id, side, status, features_json)`. Features include value delta, period gap, GSTIN edit distance, duplicate flag, supplier filing date if known.

## Verification states
Match decisions carry **Verified** only when exact or human-confirmed. Probable matches are shown as proposals. Rule changes to tolerances are tenant policy (08).

## Human gate
Review queue for probable and fuzzy pairs; the Accounts executive confirms or rejects. Confirmed pairs are stored and fed back as labelled examples for evaluation.

## Eval metrics and targets (placeholders)
- Exact tier precision 99.9% or better; probable-tier precision and recall reported by planted cause class.
- Review-queue size per 1,000 invoices and its precision (how many queue items a human actually changes).
- Throughput: 30,000 invoices in under a minute on a laptop; memory bounded.
- Baseline: a naive exact-match-only and an Excel-style lookup; report where the rule tiers add value.

## Failure modes
- Over-normalisation merges two real invoices: never auto-accept below exact; show the raw text always.
- Rounding: paise tolerances are explicit settings, not silent.
- Same invoice number reused across financial years: period is part of the key for probable tiers.
- Credit and debit notes: matched in their own pass, not mixed with invoices.

## Out of scope
Generative matching, learning-to-match models, e-way bill matching (06 uses e-way bills as evidence only).

## Assumptions to verify
The exact FY-prefix variants real suppliers use; the portal's invoice-number rules as currently published; the tolerance defaults (start with ₹1 and 0.5%, tuned on held-out).
