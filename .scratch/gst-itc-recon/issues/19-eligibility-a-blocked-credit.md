# 19: Eligibility A: blocked credit

**What to build:** Each invoice's expense is mapped to a Section 17(5) category (or none, or unknown) by System 1 with tenant mappings reused, the rule is applied from the rule table, and the result shows the rule, amount, citation and state.

**Blocked by:**

- 04 Exact match and five statuses
- 06 Jev adapter
- 07 Rule table and verification states
- 16 Law corpus and hybrid retrieval

**Status:** ready-for-agent

- [x] A tenant's confirmed mapping beats the model's proposal
- [x] Results using the blocked list carry its Needs CA state
- [x] Category accuracy and calibration are reported on held-out and shifted narrations including Hindi-English and abbreviations
- [x] Citations resolve (hard fail)

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `eligibility/` package: `categories.py` (labels MOTOR_VEHICLE, FOOD_BEVERAGE, CLUB_MEMBERSHIP, CONSTRUCTION, NONE, plus UNKNOWN), `narrations.py` (synthetic ledger and narration lines; train, held-out and 60 hand-written shifted lines), `classify.py` (keyword map, TF-IDF model, and the System 1 choice question with TF-IDF as its visible fallback), `blocked.py` (pure rule application), `evalset.py`, `api.py`. Tables `expense_category_map`, `eligibility_result`, `book_record.narration`. Page `/months/{id}/eligibility`.
- **Order of authority:** a person-confirmed ledger mapping, then a valid policy mapping (`ledger_category_map`), then a model proposal. A model category is always labelled a proposal and the result state is Unverified lead; a confirmed one can be Verified.
- **The rule:** `blocked_credit_list_17_5`, value shape `{"categories": [labels]}`. While it is Needs CA, every result carries "Needs CA", a listed category shows "cannot conclude yet" with the credit at stake, and NONE shows not blocked with the same state. Once a CA verifies it, listed categories become Blocked.
- Only the ledger name and narration reach a model (tested: no supplier name or GSTIN in the request). One question per distinct ledger-and-narration, not per invoice.
- **Citations:** a listed category cites the nearest stored passage (hybrid retrieval, as-of the month end) and the citation is re-verified against the chunk; one that does not resolve turns that result into "a person must check" and shows no citation. With no law text stored, the result says there is nothing to cite.
- **Eval (stand-in data, TF-IDF with char n-grams):** held-out (600 lines) accuracy 99.8%, shifted (60 lines) 90.0% (English 95%, Hindi-English 90%, abbreviations 85%); keyword map 90.8% held-out and 71.7% shifted. Calibration error 0.016 held-out, 0.052 shifted. System 1 is scored only on request (`POST /api/eligibility/eval/system1?n=`, a paid call per line).
- 312 tests pass. The page was run in a browser against the demo month: the backend has the deployer's OpenRouter key, so that run used real Jev for the six distinct ledgers (ledger text only): 668 invoices got NONE with about 92 to 97% confidence, and 144 (a ledger with no narration) came back UNKNOWN and are shown as "category needed".

## Known limits

- The category labels, the blocked-list value shape and the rule that a ledger decides the category are this project's encodings; the CA must confirm the list (and exceptions, such as goods vehicles) before any result can say Blocked. The research document names only four example categories and says its list is incomplete.
- Held-out accuracy is optimistic (same phrase pools as training). The shifted set is small (60 lines) and was written by me with the training wording in mind; treat 90% as an upper estimate. System 1 has not been scored on the sets.
- The demo books have no narrations, only six ledgers, so the live run is a weak test of narration reading. A mapping is per ledger, so one ledger reused for different uses ("Repairs") needs a person to look.
- No real law text is stored, so live results show no citation yet; the citation path is tested with a stand-in document.
- A console hydration warning (React 418) appeared on the page; not investigated.
- Not built here (tickets 20 to 22): payment ageing, reverse charge and imports, mixed use and ISD.
