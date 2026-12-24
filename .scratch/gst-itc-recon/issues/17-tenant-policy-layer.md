# 17: Tenant policy layer

**What to build:** Each tenant has a policy (IMS handling, tolerances, approval limits, ledger-to-category mappings, vendor handling) indexed as a second source. Precedence is law, then policy, then defaults, and a policy that contradicts current law shows as Conflicting.

**Blocked by:**

- 07 Rule table and verification states
- 16 Law corpus and hybrid retrieval

**Status:** ready-for-agent

- [x] The policy is built from an onboarding questionnaire and uploaded documents
- [x] Planted policy-versus-law conflicts are all caught (test)
- [x] The Approver owns policy and every change is versioned and audit-logged
- [x] Retrieval filters by tenant so one tenant never sees another's policy (test)

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `policy/schema.py` (ten questions and their validation: IMS handling, value tolerance, approval limit, ledger-to-category map, vendor notes, plus five answers that interact with law), `policy/check.py` (conflict checks and `effective()` precedence), `policy/api.py` (`GET/PUT /api/policy`, `/versions`, `/documents` upload and list, `/search`), tables `policy_version` (a full snapshot per change) and `source_doc.tenant_id`, page `/policy`.
- Approver only can change policy or upload documents; everyone in the tenant can read. A change needs a reason, is saved as a new version (an identical save creates none) and is audited with before and after.
- Conflicts: five planted pairs (credit-note pending, cut-off day, last claim date, claim threshold, blocked categories) are each caught as **Conflicting** once the matching rule is Verified, not flagged when the policy agrees or is stricter, and shown as **Could not check** while the rule is Needs CA (so today every one of them reads "Could not check"). A conflicting answer still saves; the conflict is displayed.
- `effective(key, default)` returns law, then policy, then default, with the source named. Only the cut-off day has a scalar law value; for the others law wins by flagging, not by replacing.
- Documents are indexed as "company policy" in their own collection with the tenant id in every point; search, the citation check and listings all filter by tenant (tested with two tenants, same text in both).
- Qdrant collections are now one per scope (law, policy, fixture). The reason: its built-in term weighting drifted after repeated deletions and produced negative scores that broke sparse search. `POST /api/law/reindex` (CA) rebuilds from Postgres; it is also how an embedder switch is carried out. 271 tests pass.

## Known limits

- The value shapes compared against law (`{"categories": [...]}` for the blocked list, `{"month","day"}`, `{"rupees"}`, `{"day"}`, `{"may_stay_pending"}`) are this project's encodings; a CA must confirm them when verifying the rules.
- Nothing yet reads policy values for decisions except through `effective()`: the matcher, IMS screen and leakage guard still use their own defaults. Wiring each consumer is left to the tickets that need it.
- Documents are plain text only (no PDF or Word); an updated document replaces the older one in search but the old text stays stored.
- The page was loaded in a browser; saving a version and uploading from it were tested through the API only. The month "claim deadline" ordering assumes an April-to-March year.
