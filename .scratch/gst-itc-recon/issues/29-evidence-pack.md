# 29: Evidence pack and gap list

**What to build:** Per invoice, exhibits (tax invoice, GSTR-2B row, payment, e-way bill or delivery proof, receipt record, supplier status) are assembled with a list of what is missing, exportable as an indexed folder.

**Blocked by:**

- 27 Notice recompute across months
- 24 Photo and PDF intake with field review

**Status:** ready-for-agent

- [x] Exhibits found by fuzzy linking stay Unverified lead until a human links them
- [x] The gap list matches planted missing exhibits in test
- [x] Each exhibit shows its source and state

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `notice/evidence.py` (assembly and the zip), `evidence_api.py`; table `exhibit`. The pack is built for the invoices that explain a notice's excess (so the notice must be recomputed first). Notice page shows each invoice's exhibits with source and state, the missing ones, a link form, and a zip download.
- Six exhibit kinds per invoice: tax invoice (the bill photo loaded at intake, or a person-linked reference), GSTR-2B row (exact portal match), payment, e-way bill or delivery proof, receipt record, supplier status (only if Verified).
- **States:** Verified only when matched exactly (portal row, bank line a person linked, e-way bill with the exact invoice number, a Verified supplier status) or linked by a person. A ledger-only or made-up payment, a bank line suggested by matching, and an e-way bill whose invoice number is written differently are Unverified leads and still count as gaps ("only an Unverified lead exists"). A person turns a lead into a Verified exhibit with "Link it"; linking checks the bank line or e-way bill exists for this company.
- **Gap list** is exactly the kinds with no Verified exhibit; a test plants which exhibits exist and checks the list equals the planted missing set.
- **Export:** zip with `INDEX.csv`, `GAPS.csv`, `README.txt` and a folder per invoice with `summary.txt` and the bill photo where there is one. Audit-logged.

## Known limits

- Receipt records, lorry receipts and delivery proof have no loader: a person links a reference text, and the system does not check the document exists. PDFs are not read, so a PDF invoice cannot be an exhibit except by reference.
- A GSTR-2B row is absent for invoices that are in the excess because they are not on the portal; that gap is correct and is the finding, not an error.
- The fuzzy lead for e-way bills is punctuation and case only; bank-line leads come from ticket 20's suggestions. Dates and amounts are not compared. The pack lists what exists and never says it is sufficient.
- Linking a bank line here creates an exhibit; it does not mark the ticket-20 payment as linked.
