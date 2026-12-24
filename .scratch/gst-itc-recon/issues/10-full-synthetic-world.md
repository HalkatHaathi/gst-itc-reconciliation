# 10: Full synthetic world and evaluation sets

**What to build:** Three fictional tenants (trader, manufacturer, two-state services firm) for six months with all 28 cause classes, a held-out seed set, a hand-written shifted set, and a 30,000-invoice scale scenario.

**Blocked by:**

- 03 Synthetic world v0

**Status:** ready-for-agent

- [x] Every class appears in every tenant over the six months
- [ ] The owner reviews the taxonomy and a sample before any scoring against it
- [ ] The shifted set (a few hundred hand-labelled cases in different formats) is never used in prompts or calibration. Built as 56 cases, not a few hundred; only the scorer can read it (tested). Open until the owner adds cases.
- [x] Model-generated surface detail (names, narrations) is cached by seed. No model is used: names and narrations are seeded and deterministic, so there is nothing to cache.
- [x] The generator includes a labelled-simulated manual baseline (minutes per exception) taken from the doc's anecdotes

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `world/full.py`: three profiles (trader, manufacturer, services), six months (2026-06 to 2026-11), all 28 classes plus MATCHED_OK in every tenant. Each class leaves a signature in the files (supplier master, supplier filings, IMS, portal fields) and `test_full_world.py` checks each signature independently. Run `python -m app.world.full --profile trader --out DIR` for files, `--sample FILE` for the owner review sheet.
- Splits: train seeds 101–103, held-out 201–203, scale 901 (30,150 books and 28,290 portal rows; builds in about 2 s, exact match under 1 s). The existing seed 1/2 demo world is untouched.
- Hand-written shifted set: `world/shifted_cases.json`, 56 cases, 2 per class, read only through `scorer.shifted_cases()`.
- `world/manual_baseline.py`: 45 min per client / 25 unmatched bills, labelled simulated and Unverified lead.
- 139 tests pass (126 before).

## Known limits

- **Owner review not done.** Open `docs/world-review-sample.md` and the shifted cases and mark what looks wrong. Nothing should be scored against this world until you have.
- Six classes are not matching exceptions by design: MATCHED_OK, SUP_TAX_UNPAID, PRT_IMS_DEEMED_ACCEPT, ELG_BLOCKED_17_5, ELG_MIXED_USE, ELG_180_DAY reconcile cleanly. They only surface once the eligibility and IMS tickets exist, so ticket 11 must score them from different inputs than the exception list.
- Invented test values, not law: blocked ledger names, the 600,000 e-invoice size, 190-day age, the 17.5/mixed-use rules. The Rules table stays the source of any real value.
- The shifted set was written by the assistant, not a domain expert, and is far smaller than planned.
- GSTR-2B key names are still unverified against a real download.
- The load path (`world/load.py`) still loads only the single-month demo; the six-month tenants are file and in-memory only, not yet in the database.
