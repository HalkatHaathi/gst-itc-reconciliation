# Messy test data and end-to-end run

One buyer (a fictional Pune packaging firm), one month (November 2026), 192 invoices from 28 fictional suppliers. Everything planted is listed in `truth.json`. Same seed, same bytes.

| Folder | What | Goes in through |
|---|---|---|
| `books/1..4` | The purchase register as four different clients would send it: Tally CSV, Busy-style Excel, Zoho-style JSON, an owner's typed notebook (Hindi names, one lump "GST Amt") | Intake page (`/api/intake/*`) |
| `books/reject/` | 15 files the app should refuse or survive | Intake |
| `portal/gstr2b_112026.json` | The matching GSTR-2B (B2B and credit notes) | `load.py` (the app has no 2B upload) |
| `portal/import_records*.json` | Customs bill-of-entry records, one good file and one bad | `POST /api/import-records` |
| `notices/` | Five typed DRC-01C-style notices: clean, no deadline, OCR-mangled, wrong type, amount that disagrees with the record | `POST /api/notices/{id}/text` |
| `invoices/FLOW_PROMPTS.md` | 21 Google Flow prompts for invoice photos plus one re-upload case, with `cases.json` as the answer key | Photo intake |

## Run it

```bash
python3 testdata/gen.py                                    # only if you want to regenerate
docker cp testdata/portal/gstr2b_112026.json gstreconiliation-backend-1:/tmp/
export DEMO_PASSWORD=$(openssl rand -hex 16)                  # keep it to sign in later
docker exec -i -e DEMO_PASSWORD gstreconiliation-backend-1 python - s4 < testdata/load.py     # new label = clean company
python3 testdata/e2e.py --label s4                         # books, review, match, imports, notices, rejects
python3 testdata/e2e.py --label s4 --photos                # after the Flow images are saved
```

The label creates company "Stress s4" with `executive@s4.test` (also approver, ca) and the password in `DEMO_PASSWORD`. To click through it yourself, sign in at http://localhost:3000 and upload the four files on the Intake page.

## What the first run found (tenant s3, API only, not the UI)

192 books rows loaded, 181 portal records. Intake flagged exactly the 6 planted bad-checksum GSTINs and every planted date and amount error (43 rows reached the review queue, 4 of them junk total rows). After a person fixed them, the match summary was 119 reconciled, 15 mismatched, 58 only in books, 47 only on portal.

Worth your attention, roughly by risk:

- **Month-first dates pass silently.** Three invoices typed as `11-05-2026` (meaning 5 Nov) read as 11 May, raise no flag and still reconcile. The books date is wrong, which matters for timing rules later.
- **Near-duplicates are not caught.** An exact second copy of a bill (even in another file) is flagged duplicate. A copy with a trailing space or different case is not: it just sits in "only in books".
- **The first column wins the field.** In the Tally file `Voucher No.` is proposed as the invoice number and the real `Supplier Inv. No.` is dropped. In `reject/extra_columns_cannot_ignore.csv` a `Voucher Type` column (value "Purchase") becomes the invoice number. There is no way to say "ignore this column".
- **Headers the app cannot place:** `Bill#`, `Sub Total`, `Net Amt`, `Amt before GST`. Leave `Net Amt` unmapped and three typed-total errors reach the books unflagged.
- **One lump GST column** (notebook file) lands in IGST, so six intra-state bills from that file show as mismatched although total tax is identical.
- **Credit notes** do not match (known, OI-009): all three sit in "only in books".
- **Reverse charge found 0 of 3**, because the law rules are all "Needs CA" (OI-004). Imports found 2 of 2, including the one booked as `BOE 123` against customs `BOE/123`.
- **Brackets, `Cr`, Indian grouping, `Rs.`, Excel serial dates** all read fine. `12,345/-`, `NIL` and `-` for zero go to review, and a person must type `0` to release them.
- **Hostile input:** `overflow_amount.csv` (a 17-digit amount) returns a 500 on commit. `hostile_strings.csv` loads with no flag, including a 60-character invoice number (the portal allows 16) and a spreadsheet-formula supplier name, so a later export could carry it.
- **Messages that mislead:** a semicolon CSV says "Two columns have the same header"; a workbook with data on sheet 2 reads sheet 1 and reports missing columns.
- **Notices:** all five behave sensibly. The wrong-type notice is refused, the conflicting amount is reported rather than applied.

"Ideal" in the table that `e2e.py` prints is what a careful accountant would want, not something the app promises.

## Photos (Flow)

1. Open `invoices/FLOW_PROMPTS.md`, paste a prompt into Flow, download the PNG as `invoices/img/<id>.png`.
2. **Check the digits in each image.** Image models drop and swap characters. `cases.json` holds what the prompt asked for; where the picture differs, edit the case to what is printed, or leave it as a deliberate misread.
3. Photo intake needs a vision model in the company's model slot (settings page). Without one it answers 503 and `e2e.py --photos` says so and stops.
4. P22 has no prompt: upload `P02.png` twice (expect "already loaded").
5. For the PDF and iPhone cases the app says it cannot read: `sips -s format pdf P02.png --out P02.pdf` and `sips -s format heic P02.png --out P02.heic`.

P01 to P05 are everyday photos. P06 to P15 are hostile layouts (crumple, blur, WhatsApp screenshot, handwriting, thermal slip, split pages, stamp over the number, cropped totals). P16 to P22 are things the app should refuse or hand to a person (bill of supply, credit note, UPI screenshot, delivery challan, proforma, an already-booked bill, the same file twice).

## Not covered, not verified

- **Photo path never run.** No images exist yet and no vision slot is set up here.
- **UI not driven.** `e2e.py` calls the API; button paths are still the untested ones in OI-010.
- **GSTR-2B layout** follows the app's own generator, not a portal download. The app's `world/load.py` reads only the first line item per invoice; `load.py` here sums all of them, so the multi-rate invoices would be undercounted through the app's own loader.
- **Not generated:** IMS actions, supplier filing history, bank and payment lines (180-day check), GSTR-3B. The existing `python -m app.world.full` writes those for three tenants.
- Rates (5 and 18) and ledger lists are test values, not a statement of current law.
