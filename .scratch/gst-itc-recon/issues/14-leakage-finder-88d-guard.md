# 14: Leakage finder and claim-versus-2B guard

**What to build:** A view shows unclaimed and unmatched ITC by age against the Section 16(4) date, a carry-forward ledger with a countdown, and a pre-filing guard that simulates the Rule 88D comparison and lists the invoices that cause any excess.

**Blocked by:**

- 04 Exact match and five statuses
- 07 Rule table and verification states

**Status:** ready-for-agent

- [x] The deadline comes from the rule table and the view shows its Needs CA state
- [x] The guard finds the excess within one rupee on every synthetic month
- [x] Carry-forward items keep their month of origin
- [x] Numbers are computed by rules, with no model arithmetic

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `leakage/guard.py` (claimed minus supported, per invoice, exact Decimal arithmetic), `ageing.py` (age table plus deadline, countdown, lapsed and due-in-30-days only when the deadline rule is Verified), `carry.py` (ledger keyed by book record; origin month kept, resolved when the match status clears), `api.py` (`GET /api/months/{id}/guard`, `/leakage`, `POST .../carry-forward`, `GET /api/carry-forward`). New seed rule `claim_comparison_threshold` (Needs CA). Page: `/months/{id}/leakage`.
- Guard check: on all 18 tenant-months (three profiles, six months, seed 101) it agrees with a separate oracle built from raw rows by exact key, within one rupee, and every month has a real excess. Checking this found a design point: the matcher leaves both copies of a duplicated invoice unpaired, which would have double-counted; the guard now credits the portal's single copy once.
- 200 tests pass.

## Known limits

- **The deadline and threshold shapes are this project's encoding**, not law: the deadline is {"month", "day"} read against the invoice's financial year; the threshold is {"rupees"} and/or {"percent"}. The CA must confirm the values and the reading before anything is shown as a countdown or flag. Both are Needs CA now, so the demo shows only ages and the excess.
- The guard runs before eligibility (tickets 19-22): blocked, restricted and late-claim credit is not taken out of "claimed". Credit notes in the books are not netted.
- The six-month tenants exist only in memory, so the carry-forward ledger is exercised in the database over one real month plus a synthetic empty second month.
- Age buckets are display edges, not a legal period. Carry-forward countdown uses the last rolled month end, not today.
