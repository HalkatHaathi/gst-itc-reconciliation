# 0009 People outside the company see only what they need

Decided with the project owner on 22 December 2026.

1. **A CA with several clients** is one login added to each client company. The home page lists the clients with the month, what is safe to claim, open bills and the return date. A value the CA checks in one company stays there (ADR 0007). The CA can then apply it to other clients, ticking each one; each company keeps its own copy and history entry.
2. **A supplier** answers through a private link added to an approved chase message. It needs no sign-in, shows only the bills in that message, and stops after 30 days. The answer (filed on a date, will file, or not our bill) is shown to the team on the bill. It changes no figure: only the next GSTR-2B does.
3. **An auditor** is a role that can open pages and download files but change nothing. The owner may limit it to chosen months.
4. **Notices:** scrutiny (ASMT-10) gets the same recompute and draft reply as DRC-01C. A demand (DRC-01) gets the figures and the evidence pack only, because a CA or lawyer answers it. The reply period can be set per notice type.
5. **A lender or investor** gets a one-page PDF the owner downloads and sends: for the last 12 months, credit that is safe, stuck (with the earliest date it must be claimed by) and lost. No link is shared from the app.

Why: a CA had to change company to see each client and redo each rule; a supplier told to file had no way to say they already had; an auditor needed someone else's login; a lender had nothing short to read.

Cost: see OI-066 for what the auditor's month limit and the supplier link do not cover.

- **Law changes found on official pages** are shared by every company, but each company's CA approves or rejects them for that company only (`proposal_decision`). One company's decision never shows as, or blocks, another's.
- **Someone who already signs in for another company** is only asked to join when an owner adds them. Nothing opens for them until they say yes on their home page with a join code the owner sends them, because no email is checked and someone else may have registered it first. The owner still learns that the email has a login, because the app sends no email to hide that.
