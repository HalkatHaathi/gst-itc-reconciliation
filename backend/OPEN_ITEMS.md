# Open items register

Every caveat, assumption, unrun check and unbuilt piece from tickets 1 to 24, so you can build on them later. Each item has a stable id.
The test `tests/test_open_items.py` reads this file. Items with a **Probe** are checked automatically: the probe returns true while the limitation still holds, so when a probe fails the item is probably resolved, and you should update or remove the item here. Items without a probe are manual: follow **Check**.

Kinds: Housekeeping, Needs CA (a chartered accountant must confirm), Needs owner, Not run (never run for real), Not built, Limit (works but narrower than it sounds), Assumption (a design choice to confirm), Decision (needs your call).

To add an item: copy a block, give it the next id, keep the six field names exactly.

### OI-001 · ticket all · Nothing is committed to git
- **Kind:** Housekeeping
- **What:** The repository is initialised on branch master with no commits. `.gitignore` already excludes `.env` and `.env.*`.
- **Build on it:** Make a first commit (check `git status` shows no `.env` first), then push to a remote so CI can run.
- **Check:** `git log --oneline` shows commits; `git ls-files | grep -c '^.env$'` prints 0.

### OI-002 · ticket all · Rotate the OpenRouter key that was pasted in chat
- **Kind:** Housekeeping
- **What:** A real key was pasted into the conversation (stored only in the gitignored `.env`). Treat it as exposed.
- **Build on it:** Create a new key at OpenRouter, put it in `.env` as `OPENROUTER_API_KEY`, revoke the old one.
- **Check:** Old key is rejected by OpenRouter; `docker-compose up` still reaches Jev with the new one (run the System 1 eval endpoint).

### OI-003 · ticket all · Dev defaults for secrets must be replaced before any deployment
- **Kind:** Housekeeping
- **What:** Dev login password (`DEV_PASSWORD` in `app/db.py`), and the dev Qdrant key (`dev-only-qdrant-key`) are development values. `SECRET_KEY` no longer has a default.
- **Build on it:** Ticket 31 (runbook) must make deployment refuse to start on dev defaults and document rotation. Rotating `SECRET_KEY` makes saved model-slot keys unreadable, so slots need their keys re-entered.
- **Check:** Start the stack with production settings and confirm it refuses dev defaults.

### OI-004 · ticket all · Three law values are standard rules nobody qualified has checked; the rest have no value
- **Kind:** Needs CA
- **What:** `section_16_4_deadline`, `rule_37_days` and `blocked_credit_list_17_5` hold values read from the official Act on 21 December 2026 and are used at once (ADR 0007). They were read by the developer's tool, not by a CA. The Act also moves the claim deadline earlier when the annual return is filed earlier; the app does not know that date. All other rules (gst_rates_post_2025_09, itc_locking_gstr3b, claim_comparison_threshold, ims_cutoff_day, ims_credit_note_pending, rule_37a_cutoff, rcm_notified_services, rcm_section_9_4, capital_goods_months, eway_threshold, notice_reply_days, tax_split_by_state, isd_common_services_from) are Needs CA, plus one Unverified lead (return_changes_2027_04), and show their state instead of a value.
- **Build on it:** A CA reads the three standard rules once for all companies, and works through the rest. Re-read the official pages after each Finance Act and update `STANDARD` with a new start date.
- **Check:** Probe `seed_all_needs_ca` covers the rules with no value; after CA work, rules show Verified in `GET /api/rules` for that company.
- **Probe:** `seed_all_needs_ca`

### OI-005 · ticket all · Rule value shapes are this project's encoding, not law
- **Kind:** Needs CA
- **What:** Shapes: deadline `{"month","day"}` read against the invoice's financial year (assumes April to March); threshold `{"rupees"}` and/or `{"percent"}`; ims_cutoff_day `{"day"}`; ims_credit_note_pending `{"may_stay_pending"}`; blocked list `{"categories": [labels]}`; rule_37_days `{"days"}`; rule_37a_cutoff `{"month","day"}`; rcm lists `{"ledgers": [labels]}`; capital_goods_months `{"months"}`; tax_split_by_state `{"same_state":"cgst_sgst","different_state":"igst"}`; isd_common_services_from (no shape validated yet).
- **Build on it:** The CA confirms each shape when verifying, or the shape is revised in code and tests. The policy layer compares policy values against these same shapes (`policy/check.py`).
- **Check:** Each shape has a unit test; a Verified row with a wrong shape must show 'not in a usable form', never a result.

### OI-006 · ticket all · Never run against a real strong, small or vision model
- **Kind:** Not run
- **What:** The tenant slots (12), second opinion and LLM-only baseline (13), small-model column mapping (23) and vision reading (24) were only tested with mock transports or stand-ins. The user declined running the second opinion against a real model ('Not now').
- **Build on it:** With explicit approval and a key, run each once and record accuracy, cost and failure modes; add the results to the scorecard.
- **Check:** Manual: real calls appear in `slot_call` with a real provider and base URL (test runs also write rows there, so look at the provider and model columns).

### OI-007 · ticket all · System 1 (Jev) is scored on only a few tasks
- **Kind:** Not run
- **What:** Jev was verified live for one 28-option form and the five-way category question (six real calls in the ticket 19 browser run). It has not been scored on the held-out and shifted sets, the cause classifier column on the scorecard says 'not run', and the reverse-charge question (21) has never been sent to it.
- **Build on it:** Run the cause, category and reverse-charge questions through Jev on the held-out and shifted sets, recalibrate (`baseline/calibration.py`) and fill the scorecard column.
- **Check:** `GET /api/scorecard` shows a System 1 column with numbers instead of 'not run'.

### OI-008 · ticket all · Synthetic data only; the demo database is one month
- **Kind:** Limit
- **What:** `world/load.py` loads one month (2026-11) for Demo A and B. The six-month worlds from `world/full.py` exist only in files and memory, so carry-forward, leakage ageing, payment ageing, imports, reverse charge, mixed use and branch rows are empty or labelled-synthetic in the demo.
- **Build on it:** Load the full world into the database (new tables for payments, imports, bank lines, IMS list, supplier filings) so every page has real-looking rows.
- **Check:** Open each worksheet page on the demo tenant and see non-empty, non-synthetic-button content.

### OI-009 · ticket all · Credit notes are not netted anywhere
- **Kind:** Limit
- **What:** Credit notes in the books are not netted in the guard (14), the payment worksheet (20), and are read as ordinary rows in file intake (23).
- **Build on it:** Decide the netting rule with a CA, then apply it in guard, payment ageing and intake.
- **Check:** A test with a credit note shows the net effect in each place.

### OI-010 · ticket all · Front-end click paths are mostly untested
- **Kind:** Limit
- **What:** Pages were built and loaded; many buttons (IMS decide and bulk accept, policy save and upload, payments link, RCM run, part D sign, intake preview, load and decide, photo upload) were only tested through the API. A React hydration warning (#418) appeared on the eligibility page and was not investigated.
- **Build on it:** Add browser-level tests (Playwright or the built-in browser) for each page's main action; investigate the hydration warning.
- **Check:** Console shows no errors on each page; each button works once in a recorded run.

### OI-011 · ticket all · Local environment and test conventions
- **Kind:** Limit
- **What:** Local Python is older than the container's, so tests and scripts run only inside the backend image (`docker-compose build -q backend` then `docker-compose run --rm backend pytest -q`; new tests are invisible until the image is rebuilt). Node modules are not installed locally, so type errors surface only at `docker-compose up -d --build frontend`. Tests mutate the shared dev database, so every new test needs cleanup fixtures (reset rules via seed, rerun matching, restore `month.invoice_count`, reindex Qdrant).
- **Build on it:** Add a CI workflow that does these steps; consider a separate test database.
- **Check:** CI run is green from a clean checkout.

### OI-012 · ticket all · New app code must not contain law numbers
- **Kind:** Limit
- **What:** `tests/test_rules.py::test_no_law_value_is_hard_coded_in_the_code` scans app code for law literals (including in comments and docstrings), and `test_world.py` bans the word that names the answer file in non-scorer code. Both caught real mistakes during builds.
- **Build on it:** Keep running them; extend the pattern list when a new law number is added to the rule table.
- **Check:** Both tests stay in the suite.

### OI-013 · ticket all · Software installs waiting for your OK
- **Kind:** Decision
- **What:** bge-m3 embeddings (FlagEmbedding, torch, about 2 GB), a PDF rasteriser or reader (tickets 23, 24, 27, 28 notices), and an OCR engine (for the classic OCR baseline) are not installed. Nothing is installed without your approval.
- **Build on it:** Approve each separately; then switch `EMBEDDER=bge-m3`, rerun `POST /api/law/eval`, add PDF reading, and run the classic OCR baseline.
- **Check:** Probes `bge_m3_absent` and `pdf_unreadable_photo` flip to resolved.
- **Probe:** `bge_m3_absent`

### OI-014 · ticket all · Three ticket boxes are left unticked on purpose
- **Kind:** Needs owner
- **What:** All 32 tickets are built. Left unticked because they need a person: ticket 30 (a CA or accounts practitioner has not reviewed the discovery documents) and ticket 31 (nobody unfamiliar has followed the runbook on another machine). Ticket 1 also has unticked boxes (CI never run on GitHub; clean checkout).
- **Build on it:** Do the reviews and the other-machine run, then tick the boxes.
- **Check:** Ticket files 30 and 31 have all boxes ticked.

### OI-015 · ticket 01 · CI workflow written but never run on GitHub
- **Kind:** Not run
- **What:** The workflow file exists; it has never executed.
- **Build on it:** Push to GitHub and fix whatever fails.
- **Check:** Green check on the first push.

### OI-016 · ticket 01 · README run steps not tried on a clean checkout
- **Kind:** Not run
- **What:** In ticket 31 the assistant followed the first-run steps in a copy holding only the files a clean checkout would have (this found and fixed the ignored `.env.example`). It was not a real clone from a remote, and not done by someone unfamiliar.
- **Build on it:** Push to a remote, clone it elsewhere and follow `backend/RUNBOOK.md` exactly.
- **Check:** The steps work with no other knowledge.

### OI-017 · ticket 10 · Owner review of the taxonomy and sample is not done
- **Kind:** Needs owner
- **What:** Nothing should be scored against the full synthetic world until the owner reads `docs/world-review-sample.md` and marks what looks wrong.
- **Build on it:** Review and mark; fix the generator for anything wrong.
- **Check:** The ticket 10 box is ticked by the owner.

### OI-018 · ticket 10 · Shifted set is 56 cases, written by the assistant
- **Kind:** Limit
- **What:** It was planned as a few hundred hand-labelled cases in different formats. Only the scorer may read it (tested). Percentages move several points per case.
- **Build on it:** Owner and a domain expert add cases in more formats and languages.
- **Check:** Probe `shifted_set_small` flips when the set exceeds 100 cases.
- **Probe:** `shifted_set_small`

### OI-019 · ticket 10 · Six classes are not matching exceptions
- **Kind:** Limit
- **What:** MATCHED_OK, SUP_TAX_UNPAID, PRT_IMS_DEEMED_ACCEPT, ELG_BLOCKED_17_5, ELG_MIXED_USE and ELG_180_DAY reconcile cleanly, so the cause classifier never sees them. They need scoring from the eligibility and IMS inputs (tickets 15, 19, 20, 22), which now exist but are not wired into the scorer.
- **Build on it:** Add scorers for these six classes from the eligibility results.
- **Check:** The scorecard has a row per class including these six.

### OI-020 · ticket 10 · Invented test values and unverified portal key names
- **Kind:** Assumption
- **What:** Invented, not law: blocked ledger names, the 600,000 e-invoice size, 190-day age, mixed-use ledger. GSTR-2B JSON key names are unverified against a real download.
- **Build on it:** Compare the JSON with a real or officially documented GSTR-2B sample; keep law values only in the rule table.
- **Check:** A schema check against an official sample passes.

### OI-021 · ticket 11 · Calibration is of the local TF-IDF model, not System 1
- **Kind:** Not run
- **What:** Thresholds come from the local model's isotonic curve. Jev is not run through the same path.
- **Build on it:** Run Jev through the same path and recalibrate before trusting any threshold for it.
- **Check:** See the all-tickets System 1 item.

### OI-022 · ticket 11 · Demo explainer uses an older 3-cause local model
- **Kind:** Limit
- **What:** Version `tfidf-logreg/demo-world/...`; once a calibration is applied its proposals are blocked by design. Latency is wall-clock on one machine; thresholds are in raw confidence units. Records carry few features so look-alike classes are confused.
- **Build on it:** Retrain the demo explainer on the full taxonomy; add evidence fields (e.g. filing date, e-invoice flag).
- **Check:** Demo explainer version string no longer says 3-cause.

### OI-023 · ticket 11 · Confusion tables, System 1 cost and latency not shown for the new scorecard
- **Kind:** Not built
- **What:** Latency, cost and confusion are in the API; the page draws confusion tables only for the older demo-world section. System 1 cost and latency are not measured.
- **Build on it:** Draw per-class confusion in the page for the full world; measure Jev cost and latency per 1,000 decisions.
- **Check:** The ticket 11 last box can be ticked.

### OI-024 · ticket 12 · Provider request shapes were written from memory
- **Kind:** Not run
- **What:** Anthropic, OpenAI and compatible request formats were never run against a real endpoint; structured output is JSON-in-text parsed, not strict schema mode.
- **Build on it:** Run one real call per provider type; switch to each provider's strict schema mode where available.
- **Check:** A real call per provider type is logged with its model version.

### OI-025 · ticket 12 · SSRF guard resolves DNS twice
- **Kind:** Limit
- **What:** The guard checks the address, then the HTTP client resolves again, so a hostile DNS server could swap the answer between.
- **Build on it:** Pin the resolved address into the connection.
- **Check:** A test with a flipping resolver is refused.

### OI-026 · ticket 13 · Second-opinion prompts and number check never met real output
- **Kind:** Not run
- **What:** Real models may format numbers or ids in ways the check rejects (fails safe to a person). The check ignores one-digit numbers and cannot catch a wrong word, only a wrong figure or id.
- **Build on it:** Run on real output and tune the check; consider checking named entities too.
- **Check:** Rejection rate on real answers is recorded.

### OI-027 · ticket 13 · No cost reporting or budget cap for slot calls
- **Kind:** Limit
- **What:** Slot calls report tokens but not money; only System 1 has a cost estimate. The LLM-only baseline costs one call per case (about 156 by default) with only a `limit` (max 500).
- **Build on it:** Add per-model price config and a tenant budget cap.
- **Check:** A run over budget is refused.

### OI-028 · ticket 14 · Guard runs before eligibility
- **Kind:** Limit
- **What:** Blocked, restricted and late-claim credit is not removed from 'claimed'. Age buckets are display edges, not a legal period. The carry-forward countdown uses the last rolled month end, not today. Six-month carry-forward is exercised in the database over one real month plus a synthetic empty one.
- **Build on it:** Feed eligibility results (19 to 22) into the guard's claimed figure; use today's date for countdowns once deadlines are verified.
- **Check:** Guard 'claimed' equals eligible credit in a test world.

### OI-029 · ticket 15 · IMS screen records decisions only
- **Kind:** Limit
- **What:** A person still acts on the portal; there is no portal IMS state in the demo database (the full world has an IMS list, not loaded). 'Verified' means rule-determined by exact match, not CA checked. Supplier names and GSTINs are shown on this screen (not sent to any model).
- **Build on it:** Load the IMS list; show portal state; consider a portal-side export for acting in bulk.
- **Check:** IMS page shows 'already accepted' from loaded portal state.

### OI-030 · ticket 16 · Recall numbers are from the hashing stand-in, on a made-up statute
- **Kind:** Not run
- **What:** 31 sections of a fictional Act, so recall at 5 and 10 saturates. Real retrieval quality is unknown.
- **Build on it:** Install bge-m3 (needs your OK), ingest real official text, rerun `POST /api/law/eval` with `EMBEDDER=bge-m3`, and write a real question set with a CA.
- **Check:** Probe `bge_m3_absent` flips; eval reports on real text.

### OI-031 · ticket 16 · No real law has been fetched; site terms and robots unread
- **Kind:** Not run
- **What:** The fetcher was tested only against a mock server. Allowlist is cbic-gst.gov.in, gst.gov.in, indiacode.nic.in.
- **Build on it:** Read the terms and robots of the three sites, then do the first live fetch by hand with the owner watching.
- **Check:** The first fetch is logged in `fetch_log` with robots honoured.

### OI-032 · ticket 16 · Fetcher and index limits
- **Kind:** Limit
- **What:** PDFs are unsupported (most circulars are PDFs); the allowlist is a constant in code; the 60 s per-host interval is checked per database not per process; collections are named by embedder so switching needs `POST /api/law/reindex` and there is no migration command; Qdrant's IDF drifts after many deletes (separate collections per scope and a reindex endpoint are the workaround). Port 6340 is used on the host because 6333 was taken by another container.
- **Build on it:** Add PDF text extraction (needs OK), a tenant-editable allowlist, a reindex migration command.
- **Check:** A circular PDF is fetched, indexed and found by a question.

### OI-033 · ticket 17 · Some policy answers inform a person but decide nothing
- **Kind:** Limit
- **What:** The rounding limit, approval limit, ledger categories, supplier notes, one-at-a-time review, credit-note, planned day, last date and flag level now act on the screens named beside each question. "Categories you always claim in full" only triggers a warning. A policy document is stored and searchable, but its text is not turned into answers. The approval limit covers confirming pairs and settling bills, not editing or loading them.
- **Build on it:** Suggest answers from an uploaded policy document for a person to accept; extend the approval limit to corrections if a company asks.
- **Check:** `tests/test_team_work.py` changes each acting answer and sees the result change.

### OI-034 · ticket 18 · Freshness monitor has no search provider, scheduler or page
- **Kind:** Not built
- **What:** Leads are submitted through `/api/freshness/leads` by a person or an external scheduler; no search service is chosen or keyed; nothing runs on a timer (use cron with `python -m app.freshness.cli TENANT_ID`); the CA workflow has no page.
- **Build on it:** Choose a search service (your decision), add a compose scheduler or cron, build the page.
- **Check:** Probe `no_freshness_search_route` flips when a search route exists.
- **Probe:** `no_freshness_search_route`

### OI-035 · ticket 18 · Freshness never ran against a real site or model
- **Kind:** Not run
- **What:** Fetches used a mock server and proposals a stand-in provider; HTML and plain text only. A version's window starts on the fetch day, not the law's effective date (the CA supplies the real date when approving).
- **Build on it:** First live run under supervision; PDF support; require an effective date on approval.
- **Check:** A real change is detected and approved end to end.

### OI-036 · ticket 19 · Blocked-credit categories, list shape and exceptions
- **Kind:** Needs CA
- **What:** Categories (motor vehicle, food and beverage, club membership, construction, none, unknown) and 'a ledger decides the category' are this project's encodings. The research document names only four example categories and says its list is incomplete; exceptions (for example goods vehicles) are not modelled.
- **Build on it:** CA supplies the real list with exceptions and effective dates.
- **Check:** Rule `blocked_credit_list_17_5` becomes Verified and results stop saying Needs CA.

### OI-037 · ticket 19 · Category classifier accuracy is optimistic
- **Kind:** Limit
- **What:** Held-out 99.8% is optimistic (same phrase pools as training). The shifted set is 60 lines written by the assistant; treat 90% as an upper estimate. The demo books have no narrations and only six ledgers. A mapping is per ledger, so a ledger reused for different uses ('Repairs') needs a person. No real law text is stored, so live results show no citation yet.
- **Build on it:** Collect real-looking narrations from the owner; load real law text so citations resolve.
- **Check:** A live result shows a citation to a real passage.

### OI-038 · ticket 20 · Payment-rule assumptions need a CA
- **Kind:** Assumption
- **What:** A payment is applied to tax and taxable value in proportion; the supplier-unpaid rule's form (cut-off after the financial year end, whole credit reversed) and how both rules interact when they overlap are assumptions. A payment on the due date counts as in time.
- **Build on it:** CA confirms or corrects each; update `eligibility/payments.py` and its hand-computed tests.
- **Check:** The 14 arithmetic tests match CA-confirmed examples.

### OI-039 · ticket 20 · Payment worksheet gaps
- **Kind:** Not built
- **What:** No memory of what an earlier return already reversed; reversals show in the month they fall due; no Approver sign-off; bank lines and payments arrive by API only (file import for bank statements not built); the supplier tax status is typed by hand and has no legitimate source feed.
- **Build on it:** Add a ledger of past reversals, sign-off, bank-statement file intake (reuse ticket 23 mapping), and decide a legitimate supplier-status source.
- **Check:** A reversal made last month is not repeated this month.

### OI-040 · ticket 21 · Reverse-charge and import handling is partial
- **Kind:** Limit
- **What:** The model question (spec `rcm`) is untested on real narrations; the local fallback only looks for the words 'reverse charge' or 'RCM'. Customs records arrive by API only; imports match the books by Bill of Entry number only. Self-invoice and payment voucher are named as steps, not generated. Reverse-charge tax is not added to the guard or leakage totals. The 100% removal figure is on easy planted rows.
- **Build on it:** Customs file intake via the ticket 23 mapper; generate vouchers; feed totals to the guard; score the question on harder narrations.
- **Check:** A harder planted set drops below 100% and is reported honestly.

### OI-041 · ticket 22 · Mixed-use formulas are the simple spec shape
- **Kind:** Assumption
- **What:** Inputs: credit x exempt / total; capital goods: credit / spread months x ratio. The real rules have an annual true-up, exclusions and the return-table layout. Non-business use is a plain percentage; common ledgers are marked by hand.
- **Build on it:** CA reviews the formulas; add the true-up and the return layout mapping; infer common ledgers.
- **Check:** Worksheet matches a CA's hand-worked year.

### OI-042 · ticket 22 · Part D gaps
- **Kind:** Not built
- **What:** Branch invoices are listed but distribution to branches is not computed; the input-service-distributor date rule has no validated value shape; sign-off covers part D only (payments and reverse-charge worksheets are unsigned); the demo has no part D rows.
- **Build on it:** Compute distribution; add sign-off to the other worksheets; load part D demo rows.
- **Check:** Probe `sign_off_part_d_only` flips when other worksheets can be signed.
- **Probe:** `sign_off_part_d_only`

### OI-043 · ticket 23 · File intake coverage and heuristics
- **Kind:** Limit
- **What:** Not read: old .xls, PDFs. Tally's XML export is read from the tag names in its published format, but no file from a real Tally has been tried. Dates are read day first (a month-first file is misread silently when both parts are 12 or less). The 24-month date window is a heuristic. The unseen-layout set is 5 invented layouts (accuracy 69%, cryptic layout 18%) and small-model proposals were never run for real. The page asks for the file again at each step.
- **Build on it:** Try real Tally exports, add month-first detection, a larger layout set from real offices, a staged upload on the page.
- **Check:** A real Purchase Register, in Excel and in XML, loads with the same totals Tally shows.

### OI-044 · ticket 24 · Photo reading accuracy is simulated
- **Kind:** Not run
- **What:** No image was rendered and no vision model called: the figures show what checks and routing add on stand-in readers. Classic OCR was not run (no engine installed). The review curve is worse than confidence-only at 5% reviewed because capped fields tie.
- **Build on it:** Collect fictional invoice photos with noise (blur, tilt, fold, bilingual), run a real vision slot and a real OCR baseline, break ties by trust then confidence.
- **Check:** The photo eval is rerun on real photos and its note drops the 'simulated' warning.

### OI-045 · ticket 24 · Photo route limits
- **Kind:** Limit
- **What:** A PDF is read only if it contains text; a scanned one is refused with advice to take a photo. Trust is a rule (confidence capped by failed checks), not System 1 as the spec described; the highlight is a box over the whole picture rather than a zoomed crop and depends on the model returning boxes; correcting a value in review works through the API (`fix`) only, not on the page.
- **Build on it:** Turn scanned PDF pages into pictures (needs a new package), a trained or System 1 trust model, a zoomed crop, an edit field on the page.
- **Check:** Probe `scanned_pdf_unread` flips when scanned PDFs are read.
- **Probe:** `scanned_pdf_unread`

### OI-046 · ticket 25 · Supplier filing feed is simulated; no legitimate source
- **Kind:** Decision
- **What:** How to see a supplier's return early and legitimately is unconfirmed (CA and platform terms). Everything shows 'simulated'. The product path uses the rules score only; the local model and System 1's Score head are not used there.
- **Build on it:** Decide a legitimate source, swap the feed (the rest should not change), then run the Score head through the same eval.
- **Check:** Probe `feed_is_simulated` flips when a non-simulated source exists.
- **Probe:** `feed_is_simulated`

### OI-047 · ticket 25 · Risk ranking is weak on the synthetic world and recency is below chance
- **Kind:** Limit
- **What:** Precision of the first 20 by risk is 50% against a 41% base rate; the recency heuristic is 33%; ordering by ITC at stake recalls only about 12% of missing invoices against 42% by risk alone. Late filers in the world do not repeat.
- **Build on it:** Revisit the world's late-filer pattern with the owner, add features (filing day, GSTR-3B status), and show risk-ordered and loss-ordered lists.
- **Check:** Rerun `GET /api/chase/eval` after any change and compare.

### OI-048 · ticket 25 · Chase inputs without data
- **Kind:** Not built
- **What:** B2C misreport and wrong-GSTIN asks have no data; `book_record.irn` and e-way bills have no loader; late history in the database path means 'not seen filed'; the e-way value is Needs CA.
- **Build on it:** Add loaders (ticket 23 mapper), a confirmed late-filing history, and verify `eway_threshold`.
- **Check:** A chase item shows an IRN or e-way flag on real loaded rows.

### OI-049 · ticket 26 · Chase drafting never ran with a real small model; Hindi unreviewed
- **Kind:** Not run
- **What:** No real small model rewrote a draft; a failing rewrite falls back to the template. Hindi templates were written by the assistant and rewrite quality in Hindi is untested.
- **Build on it:** Run real rewrites in English and Hindi, record the share that pass the check, and have a Hindi speaker read the templates.
- **Check:** Pass rate of real rewrites is recorded; the Hindi templates are signed off by a reader.

### OI-050 · ticket 26 · Chase message check is conservative and the cadence is not built
- **Kind:** Limit
- **What:** Any extra number (even a reply-by date) fails the check and needs an Approver override with a reason. The 14th, 15th and 18th follow-up cadence from spec 05 is not built; only the early-alert day is a setting. Amounts are tax amounts, at most 30 invoices per message.
- **Build on it:** Allow tenant-set dates in templates; build follow-up and deferral cadence as tenant settings; consider invoice totals.
- **Check:** A follow-up draft is proposed on the 15th and deferred on the 18th in a test.

### OI-051 · ticket 27 · Notice formula and reply period need a CA
- **Kind:** Needs CA
- **What:** The recompute assumes a notice compares credit claimed with the portal copy month by month and nets credit offered but not claimed. `notice_reply_days` is Needs CA, so the countdown works only from a typed deadline until it is verified. Only DRC-01C is supported.
- **Build on it:** A CA confirms the formula for each notice type and the reply period; add ASMT-10 and others if wanted.
- **Check:** `notice_reply_days` is Verified and a served-on date alone gives a deadline.

### OI-052 · ticket 27 · Notice eval is a self-consistency check, and notices are typed in
- **Kind:** Limit
- **What:** Precision and recall of 1.0 come from comparing with the same exact-key rule the portal uses. The notice scan or text is not read; amount, dates and type are typed. Months before the first loaded month cannot be attributed.
- **Build on it:** Parse a notice through intake (vision or text) with field checks; try real-shaped notices once available.
- **Check:** A scanned notice produces the same fields a person would type.

### OI-053 · ticket 28 · Scanned notices are not read and no strong model drafts the reply
- **Kind:** Not built
- **What:** Only typed notice text is parsed (by pattern). The reply is a deterministic template; no strong model narrative was built or run, though the checks would apply to it.
- **Build on it:** Read scans through the vision slot with field checks; add an optional strong-model narrative that must pass the same checks; run on real-shaped notices.
- **Check:** A scan gives the same fields as typing; a model draft passes or falls back to the template.

### OI-054 · ticket 28 · Reply citations depend on a corpus that is thin
- **Kind:** Limit
- **What:** References come from the law corpus (fixture and offline embeddings). Real notice-relevant provisions are not loaded, so most drafts carry none. The outcome-prediction check is a phrase list.
- **Build on it:** Load the official provisions a CA lists; extend the phrase list with a CA's examples; install bge-m3 once approved.
- **Check:** A draft for a real-shaped notice carries resolving references from official sources.

### OI-055 · ticket 29 · Evidence sources have no loaders and are not read
- **Kind:** Not built
- **What:** Receipt records, lorry receipts, delivery proof and e-way bills have no intake (the e-way table is filled by SQL or tests); a linked document reference is taken on trust; PDFs are not read. Fuzzy leads are only punctuation/case for e-way bills and ticket 20's bank suggestions.
- **Build on it:** Loaders through the ticket 23 mapper, PDF reading once approved, and leads that compare date and amount. Ask a CA which exhibits they expect.
- **Check:** A pack for a real-shaped notice lists the exhibits a CA expects.

### OI-056 · ticket 29 · Linking an exhibit does not update the payment ticket's own records
- **Kind:** Limit
- **What:** Linking a bank line in the pack creates an exhibit only; the ticket-20 bank line stays 'Unverified lead' there, so the two screens can disagree.
- **Build on it:** Route the pack's link through the payments link action.
- **Check:** After linking in the pack, the payments page shows the line as Linked.

### OI-057 · ticket 30 · Discovery documents have not been reviewed by a CA or accounts practitioner
- **Kind:** Needs owner
- **What:** The brief and interview script are drafts. The owner must send the review request to a real CA or accounts practitioner and record the reviewer, date and source in `backend/discovery/brief.md` before sharing. The consent wording is the owner's choice.
- **Build on it:** After a review, change the status lines, fix anything wrong, and use the script in a real interview with the note template.
- **Check:** `Review status:` in both files names a reviewer and date; the discovery tests are updated to expect that.

### OI-058 · ticket 30 · Interview script covers the document's questions, not a validated protocol
- **Kind:** Limit
- **What:** The script has not been run with anyone, so length, order and wording are untested. The added questions Q17 to Q22 are the build's own; the hypotheses come from anecdote and are Unverified leads.
- **Build on it:** Pilot the script once, shorten it, and move hypotheses to supported or contradicted from real notes.
- **Check:** At least one completed note template exists.

### OI-059 · ticket 31 · Runbook not followed by someone unfamiliar on a different machine
- **Kind:** Needs owner
- **What:** The cold run (about 5.5 minutes) was done by the assistant on this machine with base images cached. Backup restore was not drilled. Section 5 of the runbook says so.
- **Build on it:** Have another person follow the runbook on a clean machine and record the time and every stumble; run a restore drill.
- **Check:** A recorded time and drill result in the ticket; runbook fixes from the stumbles.

### OI-060 · ticket 31 · Ops status has no page and no outbound alerts; stack is dev-grade
- **Kind:** Not built
- **What:** Monitoring is an endpoint read on demand. Caps are daily, UTC, System 1 in dollars (estimated) and slots by call count. TLS, real sign-in, rate limiting and off-site backups are not done (runbook section 9).
- **Build on it:** Add a status page and a scheduled check that sends alerts; harden before any real data.
- **Check:** An alert reaches a person without them looking; section 9 items done and reviewed.

### OI-061 · ticket 32 · The demo, trust note, onboarding runbook and two-week plan have not been reviewed or rehearsed with real people
- **Kind:** Needs owner
- **What:** The demo test uses a stand-in picture reader, so a live run needs the vision slot turned on with a real model and a real photo. The trust note, onboarding runbook and two-week plan say 'Not reviewed'; a CA should read the trust note and the eligibility parts before sharing. Onboarding times are estimates. Consent wording and any client agreement are the owner's.
- **Build on it:** Rehearse the demo once with a real vision model; send the trust note to a CA; change the status lines after review.
- **Check:** The three documents name a reviewer and date; a recorded live demo run exists.

### OI-062 · ticket 32 · The results page recomputes its figures on every load
- **Kind:** Limit
- **What:** `/api/results` runs the evaluations when asked (a few seconds, no cache) and lists the register by reading the file. The figures are synthetic and some rest on simulated inputs; the page says so. The cause scorecard is the local model's, with System 1 not run.
- **Build on it:** Cache results per build; add System 1 and real-model rows once they have been run.
- **Check:** A real-model row appears on the page with its own label.

### OI-063 · ticket all · GSTR-2B upload has never seen a real file
- **Kind:** Not run
- **What:** `intake/gstr2b.py` was written from the public format. It loads supplier invoices and credit or debit notes. Amendments, ISD credits and imports in the file are counted and reported on screen, not loaded.
- **Build on it:** Try it on a real JSON and a real Excel from the portal, then load amendments (they replace the original invoice).
- **Check:** Totals per section equal the portal's own summary for a real month.

### OI-064 · ticket all · Open sign-up has no email check, password reset or limit on new accounts
- **Kind:** Not built
- **What:** Anyone who can reach the site can create a company for any valid GSTIN, and each company gets the shared AI allowance. A forgotten password can only be replaced from the command line. An owner cannot invite staff from the screen.
- **Build on it:** Email verification, reset by email, a rate limit in front of `/api/signup`, team invites.
- **Check:** A second sign-up from an unverified address cannot use the shared AI key.

### OI-065 · ticket all · One answer per supplier decides all of that supplier's bills
- **Kind:** Limit
- **What:** The owner says once what they buy from a supplier. A supplier who sells both stock and staff food gets one answer for both. "Not sure, or a mix" sends all of it to a CA.
- **Build on it:** Let one bill override its supplier's answer.
- **Check:** Two bills from one supplier can carry different answers.

### OI-066 · ticket all · Outsiders: what the auditor limit and the supplier link do not cover
- **Kind:** Limit
- **What:** An auditor given chosen months is kept to them on the month pages and the month list only; notices and the history log show every month. A supplier's reply link is stored as it is, so anyone who reads the database could answer in the supplier's name; it allows 20 answers and stops after 30 days. A demand notice (DRC-01) gets figures and evidence but no draft reply.
- **Build on it:** Filter notices and the history log by the auditor's months; keep only a hash of the link; a rate limit in front of `/api/reply`.
- **Check:** An auditor limited to one month cannot see another month's notice or history entries.
