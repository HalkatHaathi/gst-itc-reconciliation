# 07 Review UI and audit trail

Status: draft. Conventions: see [README](README.md).

## Purpose and gap
Every other piece proposes; this one is where humans decide. It is the "human approves, nothing is filed" boundary made concrete, and the place a stranger evaluates the whole project in ten minutes.

Gaps closed: unclear approval ownership (who accepts or rejects in IMS), the CA-versus-client split on chasing, MSMEs unaware of lost credit, the manual-verification requirement, defensible working papers.

## Stack
Next.js and Tailwind frontend; FastAPI backend; Postgres. Login with the three roles. Multi-tenant: a tenant sees only its own data, policy, models and queues.

## Screens
1. **Month board:** the 14th-to-20th window, a countdown, counts by status, and the claim-versus-2B guard result.
2. **Exceptions:** each row shows cause, probability, route taken (rules, System 1, second opinion, human), evidence with links to the exact rows, verification state, and recommended action. Accept, edit or reject.
3. **IMS decisions:** recommended accept, reject or keep pending with reasons; Approver signs; deemed-acceptance preview for the 14th.
4. **Leakage:** ageing against the deadline, carry-forward ledger.
5. **Eligibility worksheet** (04) and **Chase list** (05) with message drafts.
6. **Manual-verification queue:** everything not Verified, with reason, who must check, what to look at, source link; outcomes (confirmed, rejected, revised) are written back to the rule table with name and date.
7. **Notices** (06) and **Rules and policy** (08): view versions, propose changes, CA approves.
8. **Settings:** model slots (strong, small, vision): provider, key (write-only), optional base URL, model, capability check result.
9. **Scorecards:** read-only pages for the evals (01), clearly labelled synthetic.
10. **Audit log:** filter by actor, object and date; export.

## Audit trail
Append-only table: who, role, what, before and after, reason, model slot and version used, prompt and output hashes (not content for key material), timestamp. Rule-table and policy changes keep full history. The log cannot be turned off.

## Data model
`user(role, tenant)`, `decision(object, proposed_by[rule|system1|llm], decided_by, outcome, reason)`, `audit_event(...)`, `verification_task(object, reason, assignee_role, outcome, closed_by)`, `model_slot(tenant, slot, provider, base_url?, model, key_cipher, capability_ok)`.

## AI versus deterministic
No model in this piece. It shows model output and records decisions. An assistant panel (strong model) may answer "why is this here" from the stored evidence only, with citations; optional and last.

## Verification states
Shown as a badge on every object, with the reason on hover and in exports. Exports carry the as-of date and the states.

## Human gate
All approvals happen here. Role checks are enforced in the backend, not the UI. The system has no button that files, and no code path to the portal.

## Eval metrics and targets (placeholders)
- Task times for a scripted reviewer on the synthetic month, versus the simulated manual baseline (01); labelled simulated.
- Accessibility basics (keyboard path through the exceptions list, contrast).
- Authorisation tests: every endpoint rejects the wrong role and the wrong tenant (automated).
- Audit completeness: every state change has an event (automated).

## Failure modes
- Approval fatigue: show confidence and route; default sorting by ITC at stake; bulk accept only for Verified items.
- Cross-tenant leakage: tenant id in every query and every vector filter; tested.
- Key exposure: keys are write-only, never in responses or logs; tested.

## Out of scope
Filing, e-signature, email or messaging integrations in v1, mobile app.

## Assumptions to verify
Which approvals real teams split between executive and approver (interview script, 11).
