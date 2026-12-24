# 24: Photo and PDF intake with field review

**What to build:** Photos and PDFs of bills are read by the tenant's vision model into the same normalised record, with each field's page and region, validation, and a trust decision. Low-trust fields show the image crop beside the value for review.

**Blocked by:**

- 23 Structured intake and column mapping
- 06 Jev adapter
- 12 Tenant model settings

**Status:** ready-for-agent

- [x] A field failing validation or low trust never reaches matching unreviewed
- [x] Confirmed fields keep the image reference for the evidence pack
- [x] Field accuracy is reported per field against classic OCR plus regex and the vision model alone
- [x] A curve of missed errors versus review rate is reported
- [x] Images are stored only in the tenant's store

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `intake/vision.py` (read, clean, validate, trust), `photo_api.py`, `photo_eval.py`; tables `intake_image`, `extracted_field`. Endpoints: `POST /api/intake/photo`, `GET /api/intake/rows/{id}/fields`, `GET /api/intake/images/{id}`, `GET /api/books/{id}/source` (for the evidence pack), `GET /api/intake/photo-eval`. The `/intake` page has a photo upload; review rows show the picture with a red box on each field that needs a look, beside the value, its trust and why.
- The tenant's vision slot reads the picture and answers each field with a value, a confidence and a place (page and box). Code then validates (GSTIN checksum, date, amounts, taxable plus tax against total). A failed check caps a field's trust at 0.2 however sure the model was; an arithmetic failure cannot say which amount is wrong, so all five amounts go to review. Trust under 0.85 (a project setting) goes to a person. A row with no flags and all fields trusted goes to the books, otherwise it waits and never reaches matching until a person accepts it or rejects it. Accepting marks the open fields confirmed and keeps the image reference, the field places and who confirmed.
- Pictures are stored in the company's own rows, served only to that company (404 for another, 401 without a login, no caching), and sent only to the company's chosen vision provider. With no enabled vision slot the answer is a 503 saying how to turn it on; nothing is stored then.
- **Evaluation (simulated, 400 made-up invoices, 3,600 fields):** two stand-in readers corrupt known values (digit confused, character dropped, digits swapped). Field accuracy, classic OCR plus regex stand-in 84 to 90%, vision stand-in alone 94 to 97%, vision with checks and review 98 to 100% on the fields that were not sent to a person, at 16% of fields reviewed. Missed errors against review rate: at 20% reviewed the checks miss 15% of errors against 27% when ranking by the model's confidence alone; at 5% reviewed the confidence-only ranking is better (ties among capped fields are unordered), so the checks help most at moderate review budgets.

## Known limits

- **No real model or image was used.** The accuracy numbers say what the checks and routing add on a stand-in reader, not how well any real vision model reads Indian bills (blur, tilt, folds, bilingual, handwriting). Real accuracy needs the project owner's fictional invoice photos and a vision key; classic OCR was not run (no OCR engine installed).
- PDFs are not read (no PDF rasteriser installed; installing one needs your OK). System 1 is not used for the trust decision: it is a rule (model confidence capped by failed checks), which is simpler and testable.
- The highlight is a box over the whole picture, not a cropped zoom. Whether the provider returns usable boxes depends on the model; a missing box just means no highlight.
- Correcting a value in review is by API (`fix`) only; the page offers accept as shown or reject.
