# 05: Probable-match tiers and review queue

**What to build:** Fuzzy pairs (leading zeros, separators, financial-year prefix variants, value and date proximity, one-character GSTIN fixes) go to a review queue. A human confirms or rejects; nothing below exact is final without that.

**Blocked by:**

- 04 Exact match and five statuses
- 02 Roles, tenant isolation, audit log

**Status:** ready-for-agent

- [x] Each probable tier is configurable and its tolerance is an explicit setting
- [x] Confirm and reject are audit-logged with the reviewer
- [x] Confirmed pairs are stored for later evaluation
- [x] Queue size per 1,000 invoices and the share of items a human changes are reported

**Spec:** see docs/specs/README.md for the piece this belongs to.

**Built (notes):**
- Three rule tiers, tried in order per book record (`backend/app/match/probable.py`): number matches once case, separators, leading zeros and the financial-year part are ignored (0.95); same supplier with amounts and date inside tolerance (0.70); GSTIN one character off with the same number and exact amounts (0.80). More than one candidate lowers the score by 0.05 each and is flagged on the screen.
- Tolerances are a per-tenant `match_settings` row (rupee amount, percentage, date window, which tiers are on). Approver and CA can change them; each change is audited with before and after. They apply from the next run.
- Proposals are stored with their evidence. Confirm and reject (executive or approver) are audited with the reviewer, kept for later evaluation, and survive re-runs: confirmed pairs are re-applied, rejected pairs are never proposed again, pending ids stay stable.
- Reported on the review page and API: queue size per 1,000 invoices (50.5 on Demo A) and the share of suggestions a person rejected. `python -m app.world.scorer` compares proposals with the planted causes: all 41 planted number-format cases got a correct proposal (35 by the number tier, 6 by value-and-date), no wrong ones.
- 62 backend tests pass; confirm checked by hand on the review page.

**Known limits:**
- The 100% on the synthetic month is expected: the generator's variants are exactly the ones the rules were written for. Ticket 10's messier data is the real test.
- The GSTIN-fix tier is only unit tested; the synthetic data plants no GSTIN typos in books.
- "Share rejected" is the only measure of how often a person changes a suggestion. Confirming a pair that was wrong in a way the reviewer missed is not detectable.
- A confirmed pair with different amounts becomes `mismatched`, so it still needs the later explainer step.
- Settings are read at run time only; there is no settings page yet (API only).
