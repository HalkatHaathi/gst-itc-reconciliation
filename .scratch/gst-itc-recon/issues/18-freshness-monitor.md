# 18: Freshness monitor

**What to build:** A scheduled and on-demand search checks for changes. Only allowlisted official domains can propose a corpus or rule update; anything else becomes an Unverified lead and is never cited as law. A CA approves proposals.

**Blocked by:**

- 07 Rule table and verification states
- 16 Law corpus and hybrid retrieval

**Status:** ready-for-agent

- [x] The allowlist is enforced in code, not in a prompt (test)
- [x] A changed document is diffed and the affected rules, specs and policies are listed
- [x] A model-proposed rule change includes the exact supporting passage and is a proposal only
- [x] Planted document changes are detected in test

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `freshness/` package: `diff.py` (paragraph diff, spacing ignored), `monitor.py` (refresh, model proposals, impact, approval), `api.py` (`/api/freshness/watch`, `/run`, `/changes`, `/changes/{id}/proposals`, `/proposals`, `/proposals/{id}/approve|reject`, `/leads`), `cli.py` (`python -m app.freshness.cli TENANT_ID` for a schedule). Tables `watch`, `doc_change`, `change_proposal`, `lead`.
- **Allowlist is code:** a watch must be an https address whose host is on the official list (`law/fetch.py`), checked by `monitor.official_https`; look-alike hosts and user-info tricks are refused. Search hits from anywhere are stored only as leads (state Unverified lead, `citable: false`); nothing from a lead enters `source_doc` or the index, so it cannot be cited.
- **Change detection:** a CA lists official pages to watch with the rules and spec files each one affects. A run re-fetches with the polite fetcher (robots, 60 s per host, so a second page on the same host is "deferred" to the next run), stores the new text, ends the old version's window the day before, rebuilds the law index and records the added and removed paragraphs. First fetch is a baseline; spacing-only changes are not changes.
- **Impact:** each change lists the rules, the spec files and, for the caller's own tenant only, the policy answers tied to those rules.
- **Proposals:** a strong-slot model is asked per watched rule for `{changed, proposed_value, passage}`. It is kept only if the passage is a sentence in the text that was added (not old text, not invented), resolves to a stored chunk, and the rule is one the watch covers; anything else is dropped and the change stays on the list for a person. Page text is marked as data in the prompt, and nothing a page says reaches any table. Without an enabled strong model the change records a note. A CA can also propose by hand under the same checks.
- **Decision:** only a CA approves, with the source checked and the date it takes effect. That writes a new dated Verified rule row (who, when, source), ends the old row's window the day before, adds a rule event and an audit entry. A proposal is decided once. Rejecting changes no rule. 294 tests pass.

## Known limits

- **No search provider is wired.** The "search" part is: leads submitted through `/leads` (by a person, or by a scheduler script that has a search tool) are classified in code. The monitor itself only re-fetches the watch list. Choosing and keying a search service is a decision for you.
- **Not scheduled by compose.** The same code runs on demand or from cron via the CLI; nothing runs on a timer here.
- **Never run against a real site or a real model:** fetches use a mock server, proposals a stand-in provider. HTML and plain text only (no PDFs).
- A version's window starts on the day it was fetched, which is not the law's effective date; the CA supplies the real effective date when approving.
- No page in the app yet: the CA workflow is API only.
