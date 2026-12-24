# 11 FDE wrapper

Status: draft. Conventions: see [README](README.md).

## Purpose and gap
The code is half the story. A forward deployed engineer is judged on how they discover a customer's problem, adapt a system to the customer's way of working, deploy it, prove it works, and hand it over. This piece produces those artifacts, written alongside the build, not after it. It is what turns "I built a tool" into "I ran an engagement".

Gaps closed: the doc's Week 1 and 2 interview plan and open questions; baseline measurement; company-specific rules; deployment and trust ("what would you never let software do without approval").

## Deliverables
1. **Discovery brief:** the problem, the people (CA firm, SME accounts team, approver), the monthly cycle (days 1 to 20), what is measured, and the hypotheses to test (from the doc and the Reddit threads), each marked a hypothesis.
2. **Interview script:** the doc's open questions, grouped by what each answer would change (size and cost, cause of mismatches, data and process, eligibility and notices, tools and trust), plus a one-page note-taking template and a consent line for sharing anonymised answers.
3. **Onboarding runbook:** how a new tenant gets onto the system: collect sample exports, build the column map, run the first reconciliation, draft the policy file from the interview, set model slots, calibrate, review. With a checklist and the time each step should take.
4. **Deployment runbook:** `docker compose up` (Postgres, Qdrant, backend, frontend), environment variables, secrets handling, backups, upgrade steps, what to monitor (cost caps, queue sizes, calibration drift), and a rollback.
5. **Trust and safety note:** the boundaries (recommend and prepare; a human approves; nothing filed), where data goes (which provider sees what), the audit log, and how to turn each model off.
6. **First two weeks at a real client:** day-by-day plan: shadow the monthly cycle, collect a month of real exports under an agreement, measure the manual baseline (hours per month, share of unmatched, how many resolved before the 20th), run the pipeline in parallel without acting, compare to the CA's final decisions, then agree the next month.
7. **Results page:** the scorecards with the synthetic label, the shifted-set numbers, the baseline ladder, and a plain "where it does not work yet" list.
8. **Demo script:** a 10-minute walkthrough that follows one invoice from a photo through to a signed decision, then one notice through to a draft reply.

## Success measures for a real engagement (not claimed for this project)
Hours per cycle before and after; share of exceptions explained correctly as judged by the CA; credit delayed or lost (rupees) before and after; reviewer override rate; time to answer a notice. This project reports none of these as real; it reports simulated equivalents.

## Verification states
Anything taken from the doc's anecdotes or the Reddit threads is written as **Unverified lead**. The four CA items are **Needs CA** here too.

## Human gate
The project owner reviews each artifact; a CA is asked to review the trust note and the eligibility parts before any outward sharing.

## Eval
- A person unfamiliar with the project can run the stack from the deployment runbook in under 30 minutes (tested by a clean-machine run).
- The interview script covers every open question in the doc (checklist).
- The demo script runs end to end on the synthetic tenant without manual fixes.

## Failure modes
Overclaiming: the results page keeps the label "synthetic" and separates measured from simulated figures. Stale advice: all legal statements point to the knowledge layer's as-of date.

## Out of scope
Sales material, pricing (the threads conflict, so no price point is set), legal agreements.

## Assumptions to verify
Whether the owner can get a CA or accounts person to review; consent wording for any real interview (the owner's choice, not legal advice).
