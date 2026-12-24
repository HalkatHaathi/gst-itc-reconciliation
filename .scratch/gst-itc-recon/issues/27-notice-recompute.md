# 27: Notice recompute across months

**What to build:** Given a month and tax head, the system recomputes ITC claimed versus 2B across prior months and attributes the difference to invoices and the month each belonged to.

**Blocked by:**

- 14 Leakage finder and claim-versus-2B guard

**Status:** ready-for-agent

- [x] All arithmetic is by rules and unit-tested
- [x] Precision and recall of the explaining invoice set are reported on planted notices
- [x] A countdown shows days left to the reply deadline

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `notice/rules.py` (pure arithmetic: months up to the notice month, gaps, cumulative net, belongs-to, countdown), `api.py`, `evalset.py`; tables `notice`, `notice_recompute`; the guard now takes a tax head (`total`, `igst`, `cgst`, `sgst`) in both its database and in-memory forms; new Needs CA rule `notice_reply_days`. Pages `/notices` and `/notices/{id}`.
- Only DRC-01C is supported; any other type is refused with a message and nothing is recorded. A notice names a month and tax head; the recompute runs the claim-versus-portal guard for every month held up to that month, sums them, nets credit offered on the portal but not claimed, and attributes the notice month's excess to invoices with the month each belongs to (where the portal shows it, else the invoice date's month) and a plain statement of what it is. Months with no data between the first and the notice month are listed as gaps. The difference from the amount the notice states is shown.
- The countdown uses the deadline typed from the notice; otherwise served-on plus the reply period only if `notice_reply_days` is Verified; otherwise it says Could not check. Past deadlines show as overdue.
- **Eval on planted notices** (6 months × 4 tax heads = 24 notices, synthetic): 937 invoices explain the excess; precision 1.0 and recall 1.0 against a count made straight from the raw rows by exact key; 51 invoices the world planted as claimed in one month and on the portal in another were all given the right month; per-invoice excess adds to the total with zero difference.

## Known limits

- The perfect score is because the reference is the same exact-key rule the portal uses; it tests the pipeline (database path, periods, heads, duplicates), not whether a notice's own figure would match. Invoices the matcher pairs only loosely (number-format differences) are still reported as excess, as a portal notice would.
- The notice's stated figure and deadline are typed in; the scan or text of a notice is not parsed (ticket 28/intake path), and the notice's own formula (cumulative or single month, what it nets) is assumed to be this one, which a CA should confirm. No narrative, evidence pack or reply here (tickets 28 and 29).
- Months before the first loaded month are unknown, so older invoices cannot be attributed; gaps inside the range are listed.
