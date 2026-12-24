# 0006 Jev (System 1) is dropped from the product

Jev is off for every tenant (`tenant.system1_enabled` defaults to false), its settings and scorecard screens are removed, and no decision text goes to OpenRouter. Cause, category and reverse-charge questions use the local model (TF-IDF plus logistic regression) and the tenant's own strong model for second opinions. Supersedes the Jev parts of ADR 0003 and spec 10.

Why: a live run on 176 of the scorecard's synthetic cases scored Jev at 30% (held-out sample) and 18% (shifted set), against 78% and 30% for the local model, and its 0.95+ confidence was right only 20% of the time on the shifted set. It also added a third-party data path for no gain.

Not done: the `system1` code, `decision_call` table and its tests are still in the repo, dormant behind the off switch. Delete them in a separate change. The retired scorecard page is kept at `.scratch/retired/scorecard-page.tsx`.
