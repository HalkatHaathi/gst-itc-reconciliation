# Open items register

Every caveat, assumption, unrun check and unbuilt piece from the build, so you can build on them later. Each item has a stable id. Last reviewed against the code on 24 December 2026; measured figures were not recomputed then.
The test `tests/test_open_items.py` reads this file. Items with a **Probe** are checked automatically: the probe returns true while the limitation still holds, so when a probe fails the item is probably resolved, and you should update it here or mark it Done and drop its probe. Items without a probe are manual: follow **Check**.

Kinds: Housekeeping, Needs CA (a chartered accountant must confirm), Needs owner, Not run (never run for real), Not built, Limit (works but narrower than it sounds), Assumption (a design choice to confirm), Decision (needs your call), Done (kept so ids stay stable; not shown as open).

To add an item: copy a block, give it the next id, keep the six field names exactly.

### OI-001 · ticket all · Nothing is committed to git
- **Kind:** Done
- **What:** First commit made on 24 December 2026 on branch main and pushed to GitHub. No `.env` is tracked.
- **Build on it:** Nothing left.
- **Check:** `git ls-files | grep -c '^.env$'` prints 0.

### OI-002 · ticket all · Revoke the OpenRouter key that was pasted in chat
- **Kind:** Housekeeping
- **What:** A real key was pasted into a conversation and is still in the local `.env`. Nothing uses it any more: Jev was dropped (ADR 0006) and compose does not pass it to the app. It is not in git.
- **Build on it:** Revoke the key at OpenRouter and delete the `OPENROUTER_API_KEY` line from `.env`. No replacement is needed.
- **Check:** OpenRouter rejects the old key; `grep OPENROUTER .env` finds nothing.

### OI-003 · ticket all · The old demo password is public, and compose has development defaults
- **Kind:** Housekeeping
- **What:** The GitHub repository is public, and the first demo login password stays in its git history. The code no longer holds one: demo accounts exist only with `SEED_DEMO=1` and take `DEMO_PASSWORD` from the environment. The app refuses to start without its own `SECRET_KEY`. Compose still falls back to a known Qdrant key and a fixed database password, both reachable from this machine only; the AWS setup generates its own.
- **Build on it:** Never use the old password anywhere, and change it wherever it was, including test companies on this machine. Never set `SEED_DEMO` on a reachable server.
- **Check:** No account anywhere still uses the old password.

### OI-004 · ticket all · Three law values are standard rules nobody qualified has checked; the rest have no value
- **Kind:** Needs CA
- **What:** `section_16_4_deadline`, `rule_37_days` and `blocked_credit_list_17_5` hold values read from the official Act on 21 December 2026 and are used at once (ADR 0007). They were read by the developer's tool, not by a CA. The Act also moves the claim deadline earlier when the annual return is filed earlier; the app does not know that date. All other rules (gst_rates_post_2025_09, itc_locking_gstr3b, claim_comparison_threshold, ims_cutoff_day, ims_credit_note_pending, rule_37a_cutoff, rcm_notified_services, rcm_section_9_4, capital_goods_months, eway_threshold, notice_reply_days, tax_split_by_state, isd_common_services_from) are Needs CA, plus one Unverified lead (return_changes_2027_04), and show their state instead of a value.
- **Build on it:** A CA reads the three standard rules once for all companies, and works through the rest. Re-read the official pages after each Finance Act and update `STANDARD` with a new start date.
- **Check:** Probe `seed_all_needs_ca` covers the rules with no value; after CA work, rules show Verified in `GET /api/rules` for that company.
- **Probe:** `seed_all_needs_ca`

### OI-005 · ticket all · Rule value shapes are this project's encoding, not law
- **Kind:** Needs CA
- **What:** Shapes: deadline `{"month","day"}` read against the invoice's financial year (assumes April to March); threshold `{"rupees"}` and/or `{"percent"}`; ims_cutoff_day `{"day"}`; ims_credit_note_pending `{"may_stay_pending"}`; blocked list `{"categories": [labels], "questions": {label: text}}`; rule_37_days `{"days"}`; notice_reply_days `{"days"}` or one number per notice type; rule_37a_cutoff `{"month","day"}`; rcm lists `{"ledgers": [labels]}`; capital_goods_months `{"months"}`; tax_split_by_state `{"same_state":"cgst_sgst","different_state":"igst"}`; isd_common_services_from (no shape validated yet).
- **Build on it:** The CA confirms each shape when verifying, or the shape is revised in code and tests. The policy layer compares policy values against these same shapes (`policy/check.py`).
- **Check:** Each shape has a unit test; a Verified row with a wrong shape must show 'not in a usable form', never a result.

### OI-006 · ticket all · Second opinion, column mapping and the LLM-only baseline never ran on a real model
- **Kind:** Not run
- **What:** On 21 December 2026 Gemini read 21 bill pictures (OI-044) and wrote mismatch explanations (OI-026). The strong model has only passed its connection check. Second opinions (13), the LLM-only baseline (13), column mapping by model (23) and the fact check of reply drafts have never had a real answer. No shared key (`APP_AI_KEY`) is set, so a new company has no AI at all.
- **Build on it:** Set `APP_AI_KEY` and `APP_AI_MODEL` with a paid quota (the free one ran out), run each once, and record accuracy, cost and failures.
- **Check:** `slot_call` in the app database has successful rows for each purpose.

### OI-007 · ticket all · System 1 (Jev) is scored on only a few tasks
- **Kind:** Done
- **What:** Jev was scored on 176 cases, did worse than the local model (30% against 78% held-out, 18% against 30% shifted) and was dropped (ADR 0006). Its code is out of the app; a copy is in `.scratch/retired`.
- **Build on it:** Nothing left.
- **Check:** `git grep -i jev backend/app` finds nothing.

### OI-008 · ticket all · Synthetic data only; the demo database is one month
- **Kind:** Limit
- **What:** With `SEED_DEMO=1`, `world/load.py` loads one month (2026-11) for Demo A and B. The six-month worlds from `world/full.py` exist only in files and memory, so carry-forward, leakage ageing, payment ageing, imports, reverse charge, mixed use and branch rows are empty or labelled synthetic in the demo.
- **Build on it:** Load the full world into the database so every page has real-looking rows.
- **Check:** Open each worksheet page on the demo tenant and see non-empty content without pressing a synthetic-data button.

### OI-009 · ticket all · Credit notes are netted in the claim, but not in the payment worksheet or the guard page
- **Kind:** Limit
- **What:** Credit notes now come off the safe-to-claim figure, the Excel file and the signed figure, once each (ADR 0008), and file and photo intake recognise them. The payment worksheet still treats the original bill as fully payable, and the claim check and age table on the credit-at-risk page leave credit notes out (its safe figure takes them off).
- **Build on it:** Confirm the netting rule with a CA, then apply it to the unpaid share in `eligibility/payments.py` and to the guard page.
- **Check:** A bill settled partly by a credit note does not show as unpaid in the payment worksheet.

### OI-010 · ticket all · Front-end click paths are not tested
- **Kind:** Limit
- **What:** CI has a smoke test that signs up and loads the home page, nothing more. No test presses a button. A React hydration warning (#418) seen on the eligibility page was never investigated.
- **Build on it:** Add browser-level tests for each page's main action; check whether the hydration warning is still there.
- **Check:** Console shows no errors on each page; each button works once in a recorded run.

### OI-011 · ticket all · Tests run only inside the backend image
- **Kind:** Limit
- **What:** Local Python is older than the container's, so rebuild first (`docker-compose build -q backend`), then `docker-compose run --rm -e SEED_DEMO=1 backend pytest -q`; new tests are invisible until then. Tests have used their own `gst_test` database and search collections since 23 December 2026, and a CI workflow does these steps (OI-015).
- **Build on it:** Nothing planned; this is how the project works.
- **Check:** The full suite passes with that command.

### OI-012 · ticket all · New app code must not contain law numbers
- **Kind:** Limit
- **What:** `tests/test_rules.py::test_no_law_value_is_hard_coded_in_the_code` scans app code for law literals (including in comments and docstrings), and `test_world.py` bans the word that names the answer file in non-scorer code. Both caught real mistakes during builds.
- **Build on it:** Keep running them; extend the pattern list when a new law number is added to the rule table.
- **Check:** Both tests stay in the suite.

### OI-013 · ticket all · Software installs waiting for your OK
- **Kind:** Decision
- **What:** PDFs with text in them are now read (pypdf). Still not installed: bge-m3 run locally (FlagEmbedding, torch, about 2 GB; not needed if OI-030 uses it through OpenRouter), a package that turns scanned PDF pages into pictures, and an OCR engine (only for the classic OCR baseline). Nothing is installed without your approval.
- **Build on it:** Approve each separately; then switch `EMBEDDER=bge-m3` and rerun `POST /api/law/eval`, read scanned PDFs, and run the OCR baseline.
- **Check:** Probes `bge_m3_absent` and `scanned_pdf_unread` flip to resolved.
- **Probe:** `bge_m3_absent`

### OI-014 · ticket all · Ticket boxes left unticked
- **Kind:** Needs owner
- **What:** All 32 tickets are built. Unticked: 01 (CI run, clean checkout), 10 (owner review, bigger shifted set), 11 (confusion tables on a page), 30 (CA review of the discovery documents) and 31 (someone else follows the runbook).
- **Build on it:** See OI-015, OI-016, OI-017, OI-018, OI-023, OI-057 and OI-059, then tick the boxes.
- **Check:** `grep '\[ \]' .scratch/gst-itc-recon/issues/*.md` finds nothing.

### OI-015 · ticket 01 · CI has not run on GitHub
- **Kind:** Not run
- **What:** The workflow is on GitHub and active, but neither the push to main nor the first pull request (24 December 2026) started a run. The owner's GitHub account and its repositories return 404 to anyone signed out, which points to a restriction on the account, not a fault in the workflow. The backend tests pass locally. The branch rules in `.github/rulesets/main.json` are not turned on either. On 28 December 2026 the code was also pushed to the private repository Barnamoyy/gst-itc-reconciliation, and no run started there either.
- **Build on it:** The owner asks GitHub Support to lift the restriction; then push a commit, fix whatever fails, and turn on the branch rules (`infra/README.md`).
- **Check:** A green `ci-ok` on GitHub.

### OI-016 · ticket 01 · README run steps not tried on a clean checkout
- **Kind:** Not run
- **What:** In ticket 31 the assistant followed the first-run steps in a copy holding only the files a clean checkout would have. The code is on GitHub now, so a real clone is possible, but nobody has done it.
- **Build on it:** Clone it elsewhere and follow `backend/RUNBOOK.md` exactly.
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
- **Kind:** Done
- **What:** Jev was dropped (ADR 0006), so there is nothing else to calibrate. What remains about the local model is in OI-022.
- **Build on it:** Nothing left.
- **Check:** See OI-007.

### OI-022 · ticket 11 · The live explainer has only seen made-up data
- **Kind:** Limit
- **What:** Since 25 December 2026 every company gets the model the scorecard measures, trained on all planted causes, and a cause is named only when the records support it. So a bill that is simply missing from the portal is left as not known unless a source says the supplier has not filed: reverse charge, imports, marketplace orders and bulk journals look the same in the records. A bill the portal has in another month is called that, without saying why. A look-alike whose number is altogether different gets no cause. Two things remain: the training data is made up, and the routing cut-offs are still provisional until an approver applies the calibration (fitted on made-up data it lowers the sure mark from 0.90 to about 0.67, so wait for real history). The rules were tightened after looking at the shifted set, so its score is no longer an independent check of them.
- **Build on it:** Train on reviewed real history; add evidence fields (ledger, narration, filing date, e-invoice flag) so more causes can be named; then have an approver run `POST /api/calibration/apply`.
- **Check:** `GET /api/ops/status` no longer says the cut-offs are provisional, and the model version names reviewed history.

### OI-023 · ticket 11 · The scorecard has no page
- **Kind:** Not built
- **What:** The scorecard and its page were removed from the app with Jev; accuracy, latency and confusion tables come only from `GET /api/scorecard` and `/api/scorecard/cycle1`.
- **Build on it:** Decide whether customers need it. If not, close this and the ticket 11 box.
- **Check:** The ticket 11 last box is ticked or dropped.

### OI-024 · ticket 12 · Anthropic and OpenAI request shapes were never tried on the real services
- **Kind:** Not run
- **What:** The OpenAI-style shape works with Gemini for text and pictures (21 December 2026). The Anthropic shape, OpenAI itself and OpenRouter are untried. Structured output is JSON found in the text, not a strict schema mode.
- **Build on it:** Run one real call per provider type; use each provider's strict schema mode where available.
- **Check:** A successful real call per provider type is in `slot_call`.

### OI-025 · ticket 12 · SSRF guard resolves DNS twice
- **Kind:** Limit
- **What:** The guard checks the address, then the HTTP client resolves again, so a hostile DNS server could swap the answer between. It matters more now that anyone can sign up.
- **Build on it:** Pin the resolved address into the connection.
- **Check:** A test with a flipping resolver is refused.

### OI-026 · ticket 13 · Second opinions never met real output; explanations did once
- **Kind:** Not run
- **What:** In one real run 27 explanations came back and all 27 passed the check; 26 more calls were refused because the free quota ran out. No second opinion has been run. The check ignores one-digit numbers and cannot catch a wrong word, only a wrong figure or id.
- **Build on it:** Run second opinions on real output and tune the check; count provider errors apart from rejected answers.
- **Check:** Rejection rate on real second opinions is recorded.

### OI-027 · ticket 13 · Model spending is capped by number of calls, not money
- **Kind:** Limit
- **What:** Calls have a daily limit per company, and the shared key has one per company (50) and one for everybody (500). Tokens are recorded but not priced. The LLM-only baseline costs one call per case (about 156 by default, at most 500).
- **Build on it:** Add prices per model if a money figure is wanted.
- **Check:** The status shows an estimated cost per day.

### OI-028 · ticket 14 · The claim check and the carried list still hold credit that is not allowed
- **Kind:** Limit
- **What:** Since 24 December 2026 the credit-at-risk page shows the home page's safe figure and the same reasons, ages only credit that can still be claimed, and counts down from today. Two parts still use the whole books: the claim check, on purpose, because the portal compares that way; and the carried-forward list, which can include a blocked bill. The page says so. Age buckets are display edges, not a legal period.
- **Build on it:** Leave credit that can never be claimed out of the carried-forward list.
- **Check:** A bill answered as blocked is not carried forward.

### OI-029 · ticket 15 · IMS screen records decisions only
- **Kind:** Limit
- **What:** A person still acts on the portal; there is no portal IMS state in the demo database (the full world has an IMS list, not loaded). 'Verified' means rule-determined by exact match, not CA checked. Supplier names and GSTINs are shown on this screen (not sent to any model).
- **Build on it:** Load the IMS list; show portal state; consider a portal-side export for acting in bulk.
- **Check:** IMS page shows 'already accepted' from loaded portal state.

### OI-030 · ticket 16 · Recall numbers are from the hashing stand-in, on a made-up statute
- **Kind:** Not run
- **What:** The eval uses 31 sections of a fictional Act, so recall at 5 and 10 saturates. One real section is now stored (OI-031), too little to measure on. bge-m3 through OpenRouter is built (`EMBEDDER=bge-m3-openrouter`) but tested against a fake provider only, never the real one. Real retrieval quality is unknown.
- **Build on it:** Put a new OpenRouter key in `EMBEDDER_KEY`, set `EMBEDDER=bge-m3-openrouter`, run `POST /api/law/reindex` and `POST /api/law/eval`; load more official text; write a real question set with a CA. The AWS setup does not pass these two settings yet.
- **Check:** The eval names `bge-m3-openrouter` and reports on real text.

### OI-031 · ticket 16 · Only one section of real law is loaded
- **Kind:** Limit
- **What:** Section 17 of the CGST Act was fetched from cbic-gst.gov.in on 23 December 2026, after checking robots.txt (`python -m app.law.load_act`). The copy is dated 1 January 2022, so later amendments are missing. It must be loaded again on every new database. The general fetcher has never run on a real page, and the sites' terms of use are unread.
- **Build on it:** Read the terms; load the current sections 16 and 17 and the related rules.
- **Check:** `GET /api/law/documents` lists current official texts.

### OI-032 · ticket 16 · Fetcher and index limits
- **Kind:** Limit
- **What:** The general fetcher refuses PDFs (most circulars are PDFs); only the section 17 loader reads one. The allowlist is a constant in code; the 60 s per-host interval is checked per database; collections are named by embedder so switching needs `POST /api/law/reindex`; Qdrant's IDF drifts after many deletes. Port 6340 is used on the host because 6333 was taken by another container.
- **Build on it:** Let the fetcher read PDFs (pypdf is already installed); an allowlist companies can edit.
- **Check:** A circular PDF is fetched, indexed and found by a question.

### OI-033 · ticket 17 · Some policy answers inform a person but decide nothing
- **Kind:** Limit
- **What:** The rounding limit, approval limit, ledger categories, supplier notes, one-at-a-time review, credit-note, planned day, last date and flag level act on the screens named beside each question. "Categories you always claim in full" only triggers a warning. A policy document can be uploaded and is used to check reply drafts, but its text is not turned into answers. The approval limit covers confirming pairs and settling bills, not editing or loading them.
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

### OI-036 · ticket 19 · Blocked-credit list is a standard rule, and shorter than the Act
- **Kind:** Needs CA
- **What:** The list (vehicles, food, club, construction, personal use) and its exceptions, asked as plain questions, were read from the Act on 21 December 2026 and are used at once (ADR 0007). The Act's list is longer: gifts and lost goods, for example, are not covered.
- **Build on it:** A CA checks the list and its questions; add the missing categories.
- **Check:** Rule `blocked_credit_list_17_5` is Verified for a real company.

### OI-037 · ticket 19 · Category classifier accuracy is optimistic
- **Kind:** Limit
- **What:** Held-out 99.8% is optimistic (same phrase pools as training). The shifted set is 60 lines written by the assistant; treat 90% as an upper estimate. The demo books have no narrations and only six ledgers. The guess only fills in the form: the owner's answer decides. Section 17 is stored now, so a result can cite it, but no live result has been checked since it was loaded.
- **Build on it:** Collect real-looking narrations from the owner; run eligibility again on a loaded month and look at the citations.
- **Check:** A live result shows a citation to a real passage.

### OI-038 · ticket 20 · Payment-rule assumptions need a CA
- **Kind:** Assumption
- **What:** A payment is applied to tax and taxable value in proportion; the supplier-unpaid rule's form (cut-off after the financial year end, whole credit reversed) and how both rules interact when they overlap are assumptions. A payment on the due date counts as in time.
- **Build on it:** CA confirms or corrects each; update `eligibility/payments.py` and its hand-computed tests.
- **Check:** The 14 arithmetic tests match CA-confirmed examples.

### OI-039 · ticket 20 · Payment worksheet gaps
- **Kind:** Not built
- **What:** A list of payments can now be uploaded (CSV or Excel). Still missing: memory of what an earlier return already reversed; an Approver's sign-off on this worksheet; bank lines and the supplier's tax status have no page, only the API, and the status has no legitimate source.
- **Build on it:** Add a ledger of past reversals, sign-off, a bank-statement upload, and decide a legitimate supplier-status source.
- **Check:** A reversal made last month is not repeated this month.

### OI-040 · ticket 21 · Reverse-charge and import handling is partial
- **Kind:** Limit
- **What:** Beyond the CA's lists, a bill counts as reverse charge only if its text says 'reverse charge' or 'RCM'. Customs records arrive by API only; imports match the books by Bill of Entry number only. Self-invoice and payment voucher are named as steps, not generated. Bills recognised as reverse charge or imports are kept out of the safe-to-claim figure and marked for a CA; that tax is not in the return figures. The 100% removal figure is on easy planted rows.
- **Build on it:** A customs file upload; generate vouchers; add imports and reverse charge to the return figures; score on harder narrations.
- **Check:** A harder planted set drops below 100% and is reported honestly.

### OI-041 · ticket 22 · Mixed-use formulas are the simple spec shape
- **Kind:** Assumption
- **What:** Inputs: credit x exempt / total; capital goods: credit / spread months x ratio. The real rules have an annual true-up, exclusions and the return-table layout. Non-business use is a plain percentage. Turnover and common ledgers can only be entered through the API; no page asks for them.
- **Build on it:** CA reviews the formulas; add the true-up, the return layout and a form for the inputs.
- **Check:** Worksheet matches a CA's hand-worked year.

### OI-042 · ticket 22 · Part D gaps
- **Kind:** Not built
- **What:** Branch invoices are listed but distribution to branches is not computed; the input-service-distributor date rule has no validated value shape; sign-off covers part D only (payments and reverse-charge worksheets are unsigned); the demo has no part D rows.
- **Build on it:** Compute distribution; add sign-off to the other worksheets; load part D demo rows.
- **Check:** Probe `sign_off_part_d_only` flips when other worksheets can be signed.
- **Probe:** `sign_off_part_d_only`

### OI-043 · ticket 23 · File intake coverage and heuristics
- **Kind:** Limit
- **What:** Not read: old .xls and purchase registers in PDF. Tally's XML and Excel exports are read from the published format, but no file from a real Tally has been tried. Whether the day or the month comes first is worked out from the whole date column, for bills and payment lists. A date that could still be either waits for a person, or is refused in a payment list. One gap: a file with nothing to settle it, whose dates also fit the month read day first, is taken as day first. The 24-month date window is a heuristic. The unseen-layout set is 5 invented layouts (accuracy 69%, cryptic layout 18%) and mapping by a model has never been run for real.
- **Build on it:** Try real Tally exports; a larger layout set from real offices.
- **Check:** A real Purchase Register, in Excel and in XML, loads with the same totals Tally shows.

### OI-044 · ticket 24 · Photo reading was tried on 21 made-up pictures, not real bills
- **Kind:** Limit
- **What:** On 21 December 2026 Gemini read 21 generated pictures. Against the answer key, 5 of 152 fields were wrong across 4 of the 19 documents that have one (two GSTINs, one pair of tax amounts, one taxable value), and every wrong field was flagged. But all 21 went to review, so nothing passed straight through; a later fix for blank tax fields has not been tried on a real model. The accuracy shown by the photo eval is still simulated, and OCR was not run.
- **Build on it:** Run the 21 pictures again to see how many pass unaided, then try real bills (blur, tilt, fold, bilingual).
- **Check:** The photo eval is rerun on real photos and its note drops the 'simulated' warning.

### OI-045 · ticket 24 · Photo route limits
- **Kind:** Limit
- **What:** A PDF is read only if it contains text; a scanned one is refused with advice to take a photo. Trust is a rule (confidence capped by failed checks), not a trained model. A person can now correct every value on the page, but the page does not show where on the picture a value was read.
- **Build on it:** Turn scanned PDF pages into pictures (needs a new package); mark the place of each value on the picture.
- **Check:** Probe `scanned_pdf_unread` flips when scanned PDFs are read.
- **Probe:** `scanned_pdf_unread`

### OI-046 · ticket 25 · Supplier filing feed is simulated; no legitimate source
- **Kind:** Decision
- **What:** How to see a supplier's return early and legitimately is unconfirmed (CA and platform terms). Everything shows 'simulated'. The app uses the rules score only.
- **Build on it:** Decide a legitimate source and swap the feed (the rest should not change).
- **Check:** Probe `feed_is_simulated` flips when a non-simulated source exists.
- **Probe:** `feed_is_simulated`

### OI-047 · ticket 25 · Risk ranking is weak on the synthetic world and recency is below chance
- **Kind:** Limit
- **What:** Precision of the first 20 by risk is 50% against a 41% base rate; the recency heuristic is 33%; ordering by ITC at stake recalls only about 12% of missing invoices against 42% by risk alone. Late filers in the world do not repeat.
- **Build on it:** Revisit the world's late-filer pattern with the owner, add features (filing day, GSTR-3B status), and show risk-ordered and loss-ordered lists.
- **Check:** Rerun `GET /api/chase/eval` after any change and compare.

### OI-048 · ticket 25 · Chase inputs without data
- **Kind:** Not built
- **What:** The app has nothing to load e-invoice numbers (`book_record.irn`) or e-way bills, and no data on bills a supplier reported as consumer sales. Late history means 'not seen filed'. The e-way value is Needs CA.
- **Build on it:** Add loaders, a confirmed late-filing history, and verify `eway_threshold`.
- **Check:** A chase item shows an e-invoice or e-way flag on real loaded rows.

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
- **What:** The recompute assumes a notice compares credit claimed with the portal copy month by month and nets credit offered but not claimed. DRC-01C and ASMT-10 get a recompute and a draft reply; DRC-01 gets figures and evidence only. `notice_reply_days` is Needs CA, so the countdown needs a deadline typed or read from the notice.
- **Build on it:** A CA confirms the formula for each notice type and the reply periods.
- **Check:** `notice_reply_days` is Verified and a served-on date alone gives a deadline.

### OI-052 · ticket 27 · Notice eval is a self-consistency check
- **Kind:** Limit
- **What:** Precision and recall of 1.0 come from comparing with the same exact-key rule the portal uses. A notice PDF with text in it is now read and recorded by itself; no real notice has been tried. Months before the first loaded month cannot be attributed.
- **Build on it:** Try real-shaped notices once available.
- **Check:** A real notice gives the same fields a person would type.

### OI-053 · ticket 28 · Scanned notices are not read and no strong model drafts the reply
- **Kind:** Not built
- **What:** Typed notices and PDFs with text are parsed by pattern; scans are not. The reply is a fixed template. A strong model can check an edited reply against the cited law, but it does not write one, and that check has not run on a real model.
- **Build on it:** Read scans through the vision slot with field checks; if wanted, a model-written narrative that must pass the same checks.
- **Check:** A scan gives the same fields as typing; a model draft passes or falls back to the template.

### OI-054 · ticket 28 · Reply citations depend on a corpus that is thin
- **Kind:** Limit
- **What:** The only real law stored is section 17, which says nothing about claiming more than the portal shows, so replies skip it and carry no references. The outcome-prediction check is a phrase list.
- **Build on it:** Load the official provisions a CA lists; extend the phrase list with a CA's examples; turn on bge-m3 (OI-030).
- **Check:** A draft for a real-shaped notice carries resolving references from official sources.

### OI-055 · ticket 29 · Evidence sources have no loaders and are not read
- **Kind:** Not built
- **What:** Receipt records, lorry receipts, delivery proof and e-way bills have no intake (the e-way table is filled by SQL or tests); a linked document reference is taken on trust. Fuzzy leads are only punctuation/case for e-way bills and the bank suggestions.
- **Build on it:** Loaders and document reading, and leads that compare date and amount. Ask a CA which exhibits they expect.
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

### OI-060 · ticket 31 · Ops status has no page and no alerts; the stack in use is for development
- **Kind:** Not built
- **What:** Monitoring is an endpoint read on demand. Caps are daily, in UTC, by number of calls. TLS, a firewall with sign-in limits, managed backups and email alarms are written for AWS but not applied (OI-068).
- **Build on it:** Apply the AWS setup or do runbook section 9 another way; add a page or a scheduled check for the app's own alerts.
- **Check:** An alert reaches a person without them looking; section 9 items done and reviewed.

### OI-061 · ticket 32 · The demo, trust note, onboarding runbook and two-week plan have not been reviewed or rehearsed with real people
- **Kind:** Needs owner
- **What:** The demo test uses a stand-in picture reader, so a live run needs the vision slot turned on with a real model and a real photo. The trust note, onboarding runbook and two-week plan say 'Not reviewed'; a CA should read the trust note and the eligibility parts before sharing. Onboarding times are estimates. Consent wording and any client agreement are the owner's.
- **Build on it:** Rehearse the demo once with a real vision model; send the trust note to a CA; change the status lines after review.
- **Check:** The three documents name a reviewer and date; a recorded live demo run exists.

### OI-062 · ticket 32 · The results figures have no page and are recomputed on every call
- **Kind:** Limit
- **What:** `/api/results` runs the evaluations when asked (a few seconds, no cache) and lists this register by reading the file. No page shows it. The figures are synthetic and some rest on simulated inputs; the answer says so.
- **Build on it:** Decide whether it is needed; if so, add a page, a cache per build and real-model rows.
- **Check:** A real-model row appears with its own label.

### OI-063 · ticket all · GSTR-2B upload has never seen a real file
- **Kind:** Not run
- **What:** `intake/gstr2b.py` was written from the public format. It loads supplier invoices and credit or debit notes. Amendments, ISD credits and imports in the file are counted and reported on screen, not loaded.
- **Build on it:** Try it on a real JSON and a real Excel from the portal, then load amendments (they replace the original invoice).
- **Check:** Totals per section equal the portal's own summary for a real month.

### OI-064 · ticket all · Open sign-up has no email check, password reset by email or sign-up limit
- **Kind:** Not built
- **What:** Anyone who can reach the site can create a company for any valid GSTIN. The shared AI key has a daily limit for all companies together, so its bill is bounded, but one person can use up everybody's share. Owners can add staff and reset their passwords on the Team page; an owner who forgets their own needs the command line.
- **Build on it:** Email verification, reset by email, a limit on `/api/signup` (the AWS firewall has one, not applied yet).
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

### OI-067 · ticket all · Security audit: medium and low findings are open
- **Kind:** Housekeeping
- **What:** The audit of 23 December 2026 found 13 high issues: 12 were fixed or reduced, and one was accepted by the owner. Of the 17 medium and 7 low ones, the report marks only the sign-off race as fixed; later upgrades may have closed a few more, which nobody has rechecked. The report is kept outside this public repository.
- **Build on it:** Go through the medium findings one by one; do these and OI-064 before outside sign-ups. Revisit the accepted one then too.
- **Check:** Every finding in the report is marked fixed or accepted.

### OI-068 · ticket all · The AWS setup has never been applied
- **Kind:** Not run
- **What:** `infra/` describes the whole stack and passes an offline plan against a fake AWS. No account, domain or certificate is connected, and the deploy workflow does nothing until `AWS_ROLE_ARN` is set. It costs money every month once applied.
- **Build on it:** Price it, then follow `infra/README.md`. Settle OI-003, OI-064 and OI-067 first.
- **Check:** The deploy workflow finishes and the site answers over HTTPS.
