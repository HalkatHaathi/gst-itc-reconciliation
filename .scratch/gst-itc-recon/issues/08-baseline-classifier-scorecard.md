# 08: Baseline cause classifier and scorecard

**What to build:** A rules-only and a TF-IDF plus logistic-regression classifier predict the cause for each exception, with a scorecard page showing per-class precision and recall on held-out seeds, labelled synthetic.

**Blocked by:**

- 04 Exact match and five statuses

**Status:** ready-for-agent

- [x] Features come from the exception record only
- [x] Both baselines are reproducible from a seed
- [x] The scorecard page shows per-class numbers and a confusion matrix
- [x] The page carries a synthetic label

**Spec:** see docs/specs/README.md for the piece this belongs to.

**Built (notes):**
- `match/exceptions.py`: the exception record (status, validity flags, raw invoice number, amount differences, proposal tier) built from the entry and the matching output only. No cause label and no portal fields beyond the reported differences.
- `baseline/rules.py` (a decision list) and `baseline/tfidf.py` (TF-IDF plus logistic regression over tokens: status, flags, proposal tier, size and direction of differences, and the *shape* of the invoice number, never supplier names, GSTINs or its actual characters). `baseline/scorecard.py` trains on seeds 11-13, scores on seeds 21-23 (the demo tenants use 1 and 2), pooled; `metrics.py` gives per-class precision, recall, support, accuracy and the confusion matrix. Same arguments give byte-identical numbers (tested). Page `/scorecard`, API `/api/scorecard`.
- The planted labels reach the baselines only through `world/scorer.labelled_exceptions`; the existing test that keeps that word out of pipeline code caught a slip of mine in the new code and now passes. 109 backend tests pass; page viewed in the browser. Added scikit-learn to the backend image.

**Result and what it means:** both baselines score 100% on 291 held-out exceptions (123 number-format, 72 value-difference, 96 late-filing). That is not a finding. The generator plants three causes, the rules were written for the signals those three leave, and the proposal tier hands the number-format answer to both models. 25 of 28 classes have no examples, so nothing is measured for them. The page says all of this. The real test is ticket 10 (all 28 causes, messier data, a shifted set); until then every number is optimistic.

**Known limits:**
- Scored per book-side exception only. The 41 portal-only leftovers are the other halves of the number-format pairs and are not classified separately.
- The proposal tier is an input feature, so these baselines depend on ticket 5's matching. That is how the live pipeline would work, but it means number-format is not predicted from the invoice text alone.
- Late filing is the rules' default for anything unexplained: the "supplier-late default" the spec warns about. It cannot show its weakness until other causes exist.
- No confidence intervals yet (spec asks for them); with a perfect score they would say nothing. Add when scores are not perfect.
