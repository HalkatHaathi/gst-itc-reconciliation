# 23: Structured intake and column mapping

**What to build:** CSV, Excel, Tally export and JSON files become normalised records through a saved per-tenant column mapping.

**Blocked by:**

- 04 Exact match and five statuses

**Status:** ready-for-agent

- [x] An unseen header gets a small-model proposed mapping that a human confirms
- [x] GSTIN checksum, tax arithmetic and date sanity run on every record
- [x] Mapping accuracy is reported on unseen layouts

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `intake/read.py` (CSV, .xlsx read with the standard library only, JSON; a title above the header row is skipped), `mapping.py`, `normalise.py`, `api.py`, `evalset.py`. Tables `intake_file`, `column_map`, `intake_row`. Page `/intake` (preview, confirm, load, review queue).
- **Mapping order:** the company's saved mapping, then known synonyms (both applied without asking), then word rules and the look of the values, then the small model slot, which sees headers only, never row values. Everything after the known synonyms is a proposal; loading is refused (409) until a person confirms it, and the confirmation is saved per company and used first from then on.
- **Checks on every row:** GSTIN checksum, missing number, readable date and a date window around the month, tax arithmetic (parts against total, one rupee allowed), unreadable and negative amounts. A row with any flag goes to the review queue and never reaches the books or matching until a person accepts it (optionally with corrected values, which are re-checked) or rejects it; all decisions are audited. A row with no flag is Verified for the data only.
- Duplicate files (same bytes, same month) are refused. Missing months are created.
- **Mapping accuracy on unseen layouts (5 invented layouts, 55 fields, synthetic values):** known synonyms alone 5%, word rules plus value shape 69%; the last, deliberately cryptic layout 18%. I did not tune the rules to this set. The small model is not scored.

## Known limits

- Tally's XML export, old .xls and PDFs are not read. Credit notes in a file are read as ordinary rows (a "Cr" amount becomes negative and is flagged).
- The 24-month date window is a project heuristic, not law. Dates are read day first; a file using month first would be misread silently when both parts are 12 or less.
- The unseen-layout set is small and written by me; treat the percentages as a smoke test. No real-model run was made for the small-model proposals.
- The page asks for the file again at each step (preview, then load), because nothing is stored until Load.
