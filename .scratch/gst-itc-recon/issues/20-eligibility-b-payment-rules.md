# 20: Eligibility B: payment rules

**What to build:** Payment ageing is joined to invoices so the 180-day reversal and re-claim, and the supplier-unpaid reversal (Rule 37A), appear in a reversal and reclaim worksheet.

**Blocked by:**

- 19 Eligibility A: blocked credit

**Status:** ready-for-agent

- [x] Arithmetic cases are checked against hand-computed answers (unit tests, all pass)
- [x] Bank-line links stay Unverified lead until a human links them
- [x] The worksheet is labelled a working paper
- [x] Dates come from the rule table

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `eligibility/payments.py` (pure arithmetic), `eligibility/pay_api.py` (worksheet, payment entry, bank lines, supplier tax status, synthetic ledger). Tables `payment`, `bank_line`, `supplier_tax_status`. Two new Needs CA rules: `rule_37_days` (`{"days": n}`) and `rule_37a_cutoff` (`{"month", "day"}`). Page `/months/{id}/payments`.
- **Payment-period rule:** due = invoice date + days. A payment on the due date is in time. Credit on the unpaid share (tax x unpaid / total) is reversed the day after the due date; each later payment reclaims its proportional share on its own date, and the last payment takes the remainder so cents never leak. Payments after the as-of date are ignored and overpayment is capped. 14 hand-computed cases, all pass.
- **Supplier-unpaid rule:** the cut-off is the first occurrence of the rule's date after the invoice's financial year end (the same date logic the claim-deadline screen uses). Unpaid at the cut-off means the whole credit is reversed that day and reclaimed the day the supplier pays. The status comes from a person's entry; nothing is guessed when none exists. An invoice reversed under both rules is flagged for the CA.
- **Dates come from the rule table:** with both rules Needs CA the worksheet computes no line and says so; the ageing (unpaid by invoice age) is fact and always shown. With no payment loaded at all it refuses to compute, rather than reversing every invoice. Changing a rule value moves the dates with no code change (tested).
- **Bank lines** are suggested by amount and invoice number in the narration, shown as Unverified lead, and are not payment until a person links them; linking writes the payment, names who did it and is audited with the role. An ambiguous line gets no suggestion.
- The worksheet can be viewed for any month from the invoice month onward (`for_period`), so the exposure in later months can be seen. It is labelled a working paper, and every line shows its payment source and rule state. 338 tests pass.

## Known limits

- The demo database holds only November 2026 invoices, so no invoice is overdue in the demo until a CA verifies a period and a later month is viewed; the real behaviour is shown by the tests, not the live data. The payment ledger there is synthetic and labelled so.
- Proportional application of a payment to tax and taxable value, the form of the supplier-unpaid rule, and the order of both rules when they overlap are assumptions for a CA to confirm.
- Bank lines come in through the API only (no file import until ticket 23), and the supplier tax status is entered by hand; there is no legitimate source feed for it yet.
- Reversals are shown in the month they fall due; there is no memory of what was already reversed in an earlier return. Credit notes are not netted.
- Approver sign-off of the worksheet is not built here.
