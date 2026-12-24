# 22: Eligibility D: mixed use, ISD and scope guards

**What to build:** Mixed-use reversals (Rules 42 and 43 including the 60-month capital goods spread), ISD branch distribution, e-commerce purchases without a GSTIN, and a guard that refuses composition and unregistered buyers with an explanation.

**Blocked by:**

- 19 Eligibility A: blocked credit

**Status:** ready-for-agent

- [x] Ratios come from tenant inputs and are shown as working papers
- [x] IGST versus CGST and SGST by state follows the rule table
- [x] Invoices bought without a buyer GSTIN are flagged
- [x] The Approver signs the monthly worksheet and Needs CA rows go to the CA queue

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `eligibility/mixed.py` (pure arithmetic), `scope.py` (guard), `part_d_api.py`; tables `common_ledger`, `mixed_use_input`, `worksheet_signoff`; new columns `tenant.registration` and `book_record.recipient_gstin` (null = own number, empty = no buyer number on the invoice). Three new Needs CA rules: `capital_goods_months` (`{"months": n}`), `tax_split_by_state` (`{"same_state": "cgst_sgst", "different_state": "igst"}`), `isd_common_services_from`. Page `/months/{id}/eligibility-d`.
- **Mixed use:** the tenant marks which ledgers are common (input or capital) and enters exempt and total turnover for the month. Inputs: credit x exempt / total. Capital goods: credit / spread months x the month's ratio, only while within the spread, with the spread read from the rule table (not computed while Needs CA). A separate line shows non-business use as the tenant's own percentage. All lines say Working paper or carry the rule's state. Hand-computed cases in the tests.
- **State split:** checked only when the rule is verified; flags IGST charged within a state, and CGST and SGST charged across states, by the first two digits of the GSTINs.
- **No buyer GSTIN:** flagged with a prompt to fix the account and ask for a new invoice. **Branches:** invoices addressed to another GSTIN are grouped with a note that common services go through an input service distributor from the rule table's date.
- **Guard:** composition and unregistered tenants get a 409 with the reason from both this worksheet and the match run.
- **Sign-off:** the Approver signs the month's worksheet; the signature stores a fingerprint and the Needs CA rules at that time, and the page says when the worksheet changed after signing. Needs CA rules already sit in the CA's verification queue, and the worksheet lists which ones it depends on.

## Known limits

- The Rule 42 and Rule 43 formulas are the simple exempt-over-total shape from the spec; the real rules have more steps (annual true-up, exclusions, the Table 4(B)(1) layout) for a CA to confirm. Not mapped to the return layout.
- Common ledgers are marked by hand, not inferred. Non-business use is a plain percentage.
- Branch handling lists the invoices only; it does not compute distribution to branches. The demo database has no mixed-use, branch or buyer-less rows, so the page is empty there until inputs are entered.
- Sign-off covers this Part D worksheet only; the payments and reverse-charge worksheets are not signed yet.
