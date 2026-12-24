# Ten-minute demo

Synthetic tenant "Demo A". Sign-ins: executive, approver and ca at a.test (the password set in `DEMO_PASSWORD`). `backend/tests/test_demo.py` runs these same steps through the same endpoints with no manual fixes; the picture reader in the test is a stand-in. A real run needs the vision slot turned on in Settings.

Say first (20 seconds): "Synthetic data. The tool recommends, a person decides, nothing is filed."

| Step | Minutes | Who | Do | Show |
|---|---|---|---|---|
| D1 | 1 | Executive | Intake page: upload a photo of one bill | The system reads it; one field (the blurred date) has low trust and the row waits for review |
| D2 | 1 | Executive | Open the review row | The picture with a red box on the field, the value beside it; confirm. Nothing reaches matching before this |
| D3 | 1 | Executive | Month board: run matching | The invoice is claimed in the books and not on the portal |
| D4 | 1.5 | Executive | Run explanations; open the item | Cause proposal with the evidence it used and why, the routing (proposal or a person) |
| D5 | 1 | Approver | Accept the cause | The signed decision with name, role and time; the audit log entry |
| D6 | 1 | Executive | Notices: add a DRC-01C for the month, paste its text | Fields read with the exact words each came from; unsupported types stop |
| D7 | 1 | Executive | Recompute | Claimed against the portal month by month; the invoice behind the excess and the month it belongs to; countdown to the reply deadline |
| D8 | 1 | Executive | Evidence pack | What exists, with source and state, and what is missing; link a receipt record |
| D9 | 1 | CA | Draft the reply; mark it ready | Every number from the recompute; a failing check blocks "ready"; nothing is sent |
| D10 | 0.5 | Anyone | Results page | The synthetic label, measured and simulated figures apart, and where it does not work yet |

Total 10 minutes. If time runs short, drop D8.

If asked: "Why not just match?" Matching is a solved rule-based step here; the project's effort is on explaining mismatches, eligibility, early supplier alerts and notice support. "Is this accurate?" Only on synthetic data; see the results page.
