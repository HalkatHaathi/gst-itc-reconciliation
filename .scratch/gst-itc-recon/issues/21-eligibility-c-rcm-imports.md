# 21: Eligibility C: reverse charge and imports

**What to build:** Imports and reverse-charge purchases are recognised and removed from the unmatched list, with their own expected-credit lists.

**Blocked by:**

- 19 Eligibility A: blocked credit

**Status:** ready-for-agent

- [x] Notified RCM services come from the rule table; Section 9(4) is encoded with its narrow current scope
- [x] Import credit uses the ICEGATE reference date
- [x] The share of imports and RCM no longer listed as unmatched is measured
- [x] The RCM question to System 1 is a Noul head call on the narration

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `eligibility/rcm.py` (pure recognition), `rcm_api.py`, `rcm_eval.py`; tables `import_record`, `rcm_result`; rules `rcm_notified_services` and `rcm_section_9_4` (both Needs CA, value `{"ledgers": [labels]}`; the second is meant to hold only the narrow scope the research document describes, which a CA must confirm). Page `/months/{id}/rcm-imports`.
- Recognised among the unmatched entries: an import when the Bill of Entry number is in the customs record (fact, Verified); reverse charge when the ledger is on a usable rule list (carries the rule's state, so Needs CA recognises nothing), else when System 1 reads the narration as reverse charge at 60% or more, shown as an Unverified lead. Recognised rows leave the unmatched list and the month summary count.
- Import credit month is the ICEGATE date's month, not the booking month; customs records with no book entry are listed as expected, with a note. The reverse-charge list names the steps (cash first, self-invoice, payment voucher).
- The question goes through System 1 as spec `rcm`, a single choice question on ledger and narration only, with a local fallback that looks only for the words "reverse charge" or "RCM", so no law list is hard-coded.
- Measured (synthetic, made-up lists): planted imports and reverse-charge rows removed from unmatched 100%, ordinary rows removed wrongly 0. The planted rows are easy by construction, so treat this as a plumbing check, not accuracy.

## Known limits

- Real accuracy of the System 1 question on messy narrations is not measured; no real-model run was made.
- The demo database has no imports or reverse-charge purchases; the page uses a labelled synthetic button.
- Customs records come in by API only (no file import until ticket 23). An import is matched to the books by Bill of Entry number only.
- Self-invoice and payment voucher are noted as steps, not generated. Reverse-charge tax is not added to the leakage or guard totals.
