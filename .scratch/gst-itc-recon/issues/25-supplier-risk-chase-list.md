# 25: Supplier risk and chase list

**What to build:** A simulated supplier-filing feed (with lag and gaps, clearly labelled) drives a supplier risk score and a monthly chase list ranked by ITC at stake, with e-invoice and e-way bill flags.

**Blocked by:**

- 10 Full synthetic world and evaluation sets
- 06 Jev adapter
- 09 Explainer v1

**Status:** ready-for-agent

- [x] Every early-alert screen and export says the feed is simulated
- [x] Risk ranking is compared with a rules-only score and a recency heuristic
- [x] Recall of invoices that did go missing from 2B is reported
- [x] Composition, RCM and import suppliers are never on the chase list (test)

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `suppliers/feed.py` (simulated feed: 2-day lag, 15% of suppliers invisible, deterministic per supplier and month), `risk.py` (features, rules-only and recency scores, reasons, ask types), `evalset.py`, `api.py`; tables `supplier`, `supplier_filing`, `eway_bill`, `chase_setting`, `chase_item`; `book_record.irn`; new Needs CA rule `eway_threshold`. Page `/months/{id}/chase` and a CSV export. Spec 05 is followed for the do-not-chase list, ask types and the early-alert day (a tenant setting, default 9; the 14th/15th/18th cadence is for ticket 26).
- The chase list is built from the month's invoices that are only in the books, leaving out reverse-charge and import results, unregistered suppliers and composition suppliers. Grouped by supplier and ordered by risk times ITC at stake. Each item carries reasons, flags (no IRN for suppliers marked e-invoice mandated; no e-way bill above the rule-table value, not computed while that value is Needs CA) and the feed state. Supplier status is Verified only when a source is named; otherwise Could not check. Banner, state (Unverified lead, or Could not check with no feed), a column and the filename all say simulated.
- **Evaluation (full synthetic world, 2 held-out months, 128 supplier-months, 41% positive):** precision of the first 20 suppliers by risk: rules only 50%, local model 50%, recency heuristic 33% (below the 41% base rate). AUC 0.66, 0.69, 0.44. Share of invoices missing from 2B recalled by the first 20 suppliers ranked by risk alone: 42%, 37%, 29%; ranked by risk times ITC at stake (the list order): 12%, 10%, 12%. The world's late filers do not repeat, so history is only weakly predictive; the rules weights were written before looking at any result and were not tuned.

## Known limits

- The feed is invented; nothing legitimate is wired. The product path uses the rules score only; the local model and System 1's Score head are evaluated or not run, not used.
- History in the database path is thin: the demo has one month, so reasons mostly come from the simulated feed. "Late history" in the database path is "not seen filed", not a confirmed late filing.
- Ordering by ITC at stake costs recall (12% against 42% by risk alone): large invoices dominate. The order is the spec's; consider showing both.
- B2C misreport and wrong-GSTIN asks have no data to drive them yet (only an invalid GSTIN triggers fix_gstin). `book_record.irn` has no loader (null means unknown, empty means known absent); e-way bills have no intake.
