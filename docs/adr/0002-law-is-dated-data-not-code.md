# 0002 Law is dated data, not code or model memory

Changeable law values live in an effective-dated, source-linked rule table. Code reads it; models never state what the law is. Retrieval and models may propose changes; only a CA approves one. Values that cannot be verified are shown as such (Needs CA, Unverified lead, Stale, Conflicting, Could not check) and routed to a manual-verification queue.

Why: GST rules change often; the source document leaves four items unsettled; a wrong rule applied silently is worse than a visible "check this".

Changed in part by [0007](0007-standard-rules-and-company-rules.md): a value read from the official text may be used before a CA checks it, and a CA's decision covers their own company only.
