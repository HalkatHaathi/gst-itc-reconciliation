# 11: Calibration and cycle-1 scorecard

**What to build:** Calibration is fitted per head on held-out data, thresholds come from it, and a scorecard compares rules, TF-IDF plus logistic regression, System 1 and the router on held-out and shifted sets with a plain statement of where each wins and loses.

**Blocked by:**

- 09 Explainer v1
- 10 Full synthetic world and evaluation sets

**Status:** ready-for-agent

- [x] Expected calibration error and reliability curve are reported per head (one head so far: cause)
- [x] High and low thresholds are set from the calibration, not guessed, and are tied to the model version
- [x] Accuracy-versus-coverage curve is shown
- [ ] Per-class confusion matrix, cost and latency per 1,000 decisions are reported. Latency, cost and confusion are in the API; the page shows latency and cost but only the older demo-world section draws confusion tables. System 1 cost and latency are not measured.
- [x] A model version change blocks the high-confidence route until recalibrated
- [x] The page is labelled synthetic

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `baseline/calibration.py`: disjoint seeds (train 101-103, calibration 151-152, held-out 201-203), ECE, reliability bins, accuracy-versus-coverage, thresholds read off an isotonic calibration curve (high = lowest confidence whose calibrated accuracy reaches 95% with at least 30 items; low = highest confidence below 50%).
- `baseline/cycle1.py` + `GET /api/scorecard/cycle1`; `POST /api/calibration/apply` (approver or CA, audited) stores thresholds with `model_version` and clears `provisional`.
- Router: a stored `model_version` that differs from the answering model's version turns proposals into second opinions. A null version (never calibrated) keeps the old behaviour.
- Result on this synthetic world: held-out, TF-IDF 79.2%, rules 52.2%; router offers 60.8% as proposals at 99.9% right. Shifted set: TF-IDF 30.4%, rules 21.4%, router proposals 66.7% right at 26.8% coverage. The thresholds do not survive the shift.
- 148 tests pass.

## Known limits

- **System 1 (Jev) is not run.** No key was available; its column says so. Calibration is of the local TF-IDF model, which stands in for it. Run Jev through the same path and recalibrate before trusting any number for it.
- The demo explainer still uses the older local model (3-cause training, version `tfidf-logreg/demo-world/...`), so once a calibration is applied its proposals are blocked by design.
- Records carry few features, so look-alike classes are confused; adding evidence fields is later work.
- The six classes that reconcile cleanly are not scored. The shifted set has 56 cases, so its percentages move several points per case.
- Latency is wall-clock on one machine, and calibrated thresholds are in raw confidence units.
