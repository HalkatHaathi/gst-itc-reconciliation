# 15: IMS decision screen

**What to build:** Each supplier record gets a recommended accept, reject or keep-pending with reasons. The Approver signs off, the Accounts executive cannot, and the screen previews what will be deemed accepted on the 14th.

**Blocked by:**

- 09 Explainer v1
- 02 Roles, tenant isolation, audit log

**Status:** ready-for-agent

- [x] Credit notes that cannot be kept pending are flagged
- [x] Decisions are audit-logged with role
- [x] Nothing leaves the system: no code path to the portal exists
- [x] Bulk accept is allowed only for Verified items

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `ims/recommend.py` (pure rules), `ims/api.py` (`GET /api/months/{id}/ims`, `POST /api/ims/{portal_id}/decision`, `POST /api/months/{id}/ims/bulk-accept`), table `ims_decision`, page `/months/{id}/ims`. Two new Needs CA rules: `ims_cutoff_day` ({"day": n}) and `ims_credit_note_pending` ({"may_stay_pending": true|false}).
- Recommendation: an exact match with credit available is a Verified accept; everything else is a proposal to keep pending, quoting the explainer's cause when one exists. A credit note with no match, or one that cannot be kept pending, has no recommendation: a person decides. Until a CA verifies the credit-note rule, credit notes are flagged "needs CA".
- Only an Approver can decide (Accounts executive and CA get 403). Deciding against the recommendation needs a written reason. Bulk accept is all or nothing and takes only Verified accepts. Every decision is audited with the actor's role.
- Deemed-acceptance preview: records with no decision, plus credit notes "kept pending" when the rule says they cannot be, with the cut-off date shown only once the rule is Verified.
- The IMS package imports no network library and names no portal address (tested). 219 tests pass.

## Known limits

- **Record only.** The decision is kept here; a person still acts on the portal. There is no portal state in the demo database, so "already accepted by the portal" is not shown. The full synthetic world has an IMS list, but it is not loaded into the database.
- The cut-off and credit-note rule shapes are this project's encoding; both are Needs CA and drive the date and the credit-note flags.
- "Verified" here means rule-determined by an exact match, not checked by a CA. Recommendations for everything else are proposals.
- Supplier names and GSTINs are shown on this screen (it is not sent to any model).
- The page was loaded in a browser (780 records, 715 verified accepts, 65 pending); decision buttons and bulk accept were not clicked there, only tested through the API.
