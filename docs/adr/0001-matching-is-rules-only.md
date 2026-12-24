# 0001 Matching is rules-only

Books-to-GSTR-2B matching uses deterministic normalisation and tiered rules, with a human review queue below the exact tier. No model is in the matching path.

Why: the research says matching is a crowded, largely solved problem, and a tax lawyer reports "AI" matching is hard to trust and debug at 30,000+ entries a month. Keeping models out makes failures explainable and frees the AI work for explaining causes, which is the uncovered gap. An optional System 1 call may rank leftover candidates, off by default.
