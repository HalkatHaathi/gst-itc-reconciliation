# 07: Rule table and verification states

**What to build:** Changeable law values live in an effective-dated, source-linked table read by code. Six verification states show as badges. The manual-verification queue lists everything not Verified, with reason, who must check and a source link.

**Blocked by:**

- 02 Roles, tenant isolation, audit log

**Status:** ready-for-agent

- [x] The doc's four open items (16(4) date, 17(5) list, post-September-2025 rates, ITC locking) are seeded as Needs CA
- [x] April 2027 return changes are seeded as Unverified lead
- [x] Only a CA user can mark a row Verified, which records name, date and source checked
- [x] A test shows no deadline or list is hard-coded in code
- [x] Queue outcomes (confirmed, rejected, revised) are written back with name and date

**Spec:** see docs/specs/README.md for the piece this belongs to.

**Built (notes):**
- `rule` table (global, not per tenant, since law is shared) with effective dates, source link, one of six states, who must check, and a database check that makes `Verified` impossible without a named verifier, a time and a source. `rule_event` keeps every resolution (old value, new value, who, when, source, note). Code reads rules only through `rules.table.lookup(conn, key, as_of)`, which returns the state and says whether the value is usable (Verified only); no covering row gives Could not check, an expired-only row gives Stale.
- Seeded rows carry no values: 16(4) date, 17(5) list, post-September-2025 rates and ITC locking as Needs CA; April 2027 return changes as Unverified lead. Source links are the CBIC and GST portal home pages as starting points; the CA records the page they actually checked.
- Resolution (CA only, audited): Confirmed (needs a source, and a value must already exist), Revised (needs source and new value, keeps the old in history), Rejected (retires the row and removes it from the queue). A confirmed row cannot be resolved again.
- Page `/rules`: badges as words, the waiting list with reason, owner and source link, a CA-only form, and the full table. 92 backend tests pass; a revision was recorded by hand in the browser.

**Known limits:**
- The no-hard-coding test is a pattern scan (180, 45,000, November, 30th, 16(4), 17(5), Rule 37, Rule 88D). It exempts the taxonomy wording, the data generator and the seed file, so it catches obvious cases, not every possible one. Later tickets that read law must go through `lookup`.
- Stale, Conflicting and Could not check are produced only by `lookup` and, later, the compliance checks (tickets 16 and 17); nothing sets Conflicting yet.
- Only a CA of any tenant can verify; rules are shared, so one tenant's CA verifying changes it for all. Fine for a demo, a decision for a real multi-tenant deployment.
- The seed effective date (2017-07-01) is a placeholder the CA should set when they verify.
