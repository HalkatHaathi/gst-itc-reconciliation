# 04: Exact match and five statuses

**What to build:** Books and GSTR-2B records are normalised and matched exactly. The exceptions list shows the five Tally-style statuses (reconciled, mismatched, only in books, only on portal, mismatch in return period) with the raw text always visible.

**Blocked by:**

- 03 Synthetic world v0

**Status:** ready-for-agent

- [x] Normalisation covers GSTIN, invoice number (16-character rule), dates and paise rounding
- [x] Duplicates on either side are flagged, never merged
- [x] Exact-tier precision is reported on the synthetic month (`python -m app.world.scorer`: precision and recall 100% for both tenants; see the limit below)
- [x] Credit and debit notes are matched in their own pass

**Spec:** see docs/specs/README.md for the piece this belongs to.

**Built (notes):** matcher in `backend/app/match/` (pure rules, unit tested with 13 cases), results stored per record, an exceptions API and page, and a "run matching again" action for the executive and approver that is audited. On the synthetic month: 715 reconciled, 24 mismatched, 73 only in books (32 late filers plus the 41 number-format cases, which exact matching cannot pair), 41 only on portal, 0 mismatch in period.

**Known limits:**
- Exact precision of 100% is expected here, not an achievement: the generator makes clean records identical on both sides and plants no duplicates, no period shifts and no credit notes. Those paths are tested only with hand-made records. Real-world precision needs the messier data of ticket 10.
- The generated data has no credit or debit notes; the document-type column defaults to invoice.
- The date is reported but not compared; only supplier, number and amounts decide the status.
- Exact means case-sensitive and as written (after trimming), so `inv-1` and `INV-1` do not pair until ticket 5.
