# 28: Notice parsing and reply draft

**What to build:** A typed or scanned notice is parsed into structured fields checked against its text, and a draft reply is produced in which every number traces to a recompute row and every legal citation resolves.

**Blocked by:**

- 27 Notice recompute across months
- 16 Law corpus and hybrid retrieval
- 24 Photo and PDF intake with field review
- 12 Tenant model settings

**Status:** ready-for-agent

- [x] A draft cannot be marked ready unless the number and citation checks pass and a CA or Approver marks it
- [x] An unsupported notice type stops with a clear message
- [x] The draft states facts and cites, and never predicts an outcome
- [x] There is no filing or sending path

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `notice/parse.py` (typed text to fields, each with the exact words it came from), `reply.py` (template and checks), `reply_api.py`; tables `reply_draft` and `notice.text/parsed`. Page `/notices/{id}` gained the text box, draft, edit and mark-ready.
- **Parsing:** reads type, period, stated excess, served-on and deadline by pattern; a field the text does not state stays empty. Fields fill empty notice fields only; any disagreement with what was recorded is reported with the quote and not applied. A type other than DRC-01C stops with a message and reads nothing.
- **Draft:** a deterministic template from the recompute table: per-month figures, totals, the difference from the stated amount, the invoices with the month each belongs to, and up to two references taken from the law corpus (searched as of the notice month). With no corpus or no embedder it goes without references and says so.
- **Checks (all must pass to mark ready):** every number of two or more digits is in the recompute (or in a cited chunk); every citation resolves, with its quote in the stored chunk and in force for the notice month; every `[n]` marker has a citation; every "Section/Rule n" mentioned is in a cited chunk; no outcome prediction wording. Any edit withdraws readiness. Only a CA or Approver can mark ready; the executive can draft and edit. All steps are audit-logged.
- **No filing or sending:** no route to file, upload or send exists (a test scans the routes).

## Known limits

- Scanned or photographed notices are not read (the photo intake reads invoices only). Parsing is by pattern; unusual wording leaves fields empty, which is reported.
- No strong model writes the narrative; the template states facts only, so the draft is plain. The checks would apply equally to a model's text, but that path is not built or run.
- Citations come from whatever the law corpus holds (offline hashing embeddings, thin fixture); the dev corpus has no real notice-relevant provisions yet, so most drafts will have no references. The prediction check is a phrase list, not a reading of meaning.
- Evidence exhibits (ticket 29) are not in the draft.
