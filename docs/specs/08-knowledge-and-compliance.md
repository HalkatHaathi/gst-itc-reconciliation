# 08 Knowledge and compliance layer

Status: draft. Conventions: see [README](README.md).

## Purpose and gap
GST law changes often, the research doc has four items it could not settle, and each business has its own way of claiming ITC. This layer makes the law a versioned, source-linked body of knowledge, keeps the changing numbers in a dated rule table, layers the tenant's own policy underneath, and makes everything that cannot be verified visible and routed to a human.

Gaps closed: changing law, the doc's unverified items, Section 9(4) correction, post-September-2025 rates, ITC locking status, April 2027 proposals (recommendations, not law), company-specific practice, "what cannot be verified".

## Components
1. **Law corpus.** Official sources only (CBIC, the GST portal, India Code, Council press releases and circulars). Each document is snapshotted with source URL, fetch date, effective-from and effective-to. Chunked, embedded with bge-m3, stored in Qdrant (dense plus sparse, hybrid ranking); metadata in Postgres.
2. **Rule table.** Effective-dated rows such as `section_16_4_deadline`, `blocked_credit_list`, `rcm_notified_services`, `gst_rates`, `rule_37_days`, `rule_88d_threshold`, each linked to its source chunk and carrying a verification state. Code reads rules from here; it never hard-codes them.
3. **Tenant policy.** Per-tenant file built from the onboarding interview and uploaded documents: IMS handling, value tolerances, approval limits, ledger-to-category mappings, vendor-specific handling, who approves. Indexed as a second source labelled "company policy". Precedence: law, then company policy, then defaults. A policy that contradicts current law raises a Conflicting flag.
4. **Freshness monitor.** Scheduled and on-demand web search. Hits on allowlisted official domains may propose a corpus or rule update; hits elsewhere become Unverified leads and are never cited as law. It diffs new against stored documents and lists which rules, specs and tenant policies a change touches.
5. **Compliance checks** run before any recommendation reaches the UI.

## The four automatic checks
1. Every citation resolves to a stored chunk.
2. The cited source is current for the as-of date (effective window).
3. The result does not conflict with the rule table.
4. The result does not conflict with the tenant policy.

Failing a check never blocks silently: the item goes to the manual-verification queue with the reason.

## Verification states
Verified, Unverified lead, Stale, Conflicting, Could not check, Needs CA. The seed rule table ships with the doc's four items (16(4) date, 17(5) list, post-September-2025 rates, ITC locking in GSTR-3B) as **Needs CA**. The April 2027 return changes are recorded as **Unverified lead** (recommendation, not law). The system never promotes a row to Verified itself; only a CA user can, and that writes name, date and the source they checked.

## AI versus deterministic
| Step | Who |
|---|---|
| Fetch, snapshot, diff, chunk, index | Code |
| Retrieve candidate passages for a question | Hybrid retrieval (dense plus sparse) |
| Propose a rule-table change from a changed document | Strong model, structured output with the exact passage; proposal only |
| Check citations, dates, conflicts | Code |
| Approve a rule change | CA |

## Data model
`source_doc(url, fetched_at, hash, effective_from, effective_to, kind, domain_allowlisted)`, `chunk(doc_id, text, section_ref, qdrant_id)`, `rule(key, value, effective_from, effective_to, chunk_id, state, approved_by, approved_at)`, `policy(tenant, key, value, source_ref)`, `change_proposal(rule_key, old, new, evidence_chunk, status)`, `lead(url, domain, text, found_at)`.

## Human gate
The CA approves rule changes and clears Needs CA rows. The Approver owns tenant policy. Both are audit-logged (07).

## Eval metrics and targets (placeholders)
- Retrieval: recall at 5 and 10 on a hand-written question set, English and Hindi-English, exact section numbers included; hybrid versus dense-only versus sparse-only.
- Citation integrity: 100% of citations resolve (hard fail).
- Staleness: planted superseded rows are always flagged Stale in tests.
- Conflict detection: planted policy-versus-law conflicts caught.
- Change monitor: planted document changes detected and mapped to the right rules.

## Failure modes
- Non-official page treated as law: domain allowlist enforced in code, not in the prompt.
- Retrieval returns an outdated amendment: effective windows filter before ranking.
- Silent override by policy: precedence is enforced and the conflict is displayed.
- Scraping limits and robots: respect them; fetch cached copies; low frequency.

## Out of scope
Legal interpretation, tax advice, any unofficial summary as authority.

## Assumptions to verify
Which official feeds have stable URLs and permissive terms; the exact corpus list for v1 (start with the sections and rules in the doc); whether bge-m3 is installed locally (not found in the existing cloud-agent project, which uses an English-only small model).
