# 09 Intake and OCR

Status: draft. Conventions: see [README](README.md).

## Purpose and gap
The Reddit threads say clients with JSON data get reconciled in minutes, while small clients send photos of bills and get a manual tick-through. Books also arrive as Tally exports, Excel files with inconsistent columns, and PDFs. This piece turns all of it into the same normalised record, with a trust score per field, so 02 can match it.

Gaps closed: photos of bills, messy Excel, column mapping, manual entry errors at source, partial invoice numbers captured at intake, notices as scans (06).

## Inputs and outputs
- In: CSV, XLSX, Tally export, JSON, PDF, image (JPEG, PNG, phone photos).
- Out: normalised records (the shape 02 consumes) with per-field confidence, the source file and region per field, and flags for review.

## AI versus deterministic
| Step | Who |
|---|---|
| Structured files: map columns to the standard fields | Rules and a saved per-tenant mapping; a small model may propose a mapping for an unseen header, human confirms |
| Images and PDFs: read invoice fields | Tenant's vision model, structured output with the page and region of each field |
| Validate fields: GSTIN checksum, tax arithmetic (taxable plus tax equals total), date sanity, invoice-number rules | Rules |
| Is this field trustworthy or needs review | System 1 Noul (10) on the extracted field plus the validation results |

Rule: a field that fails validation or has a low trust probability never goes straight to matching. It goes to the review screen with the image crop beside the value.

## Data model
`intake_file(tenant, kind, hash, received_at)`, `extracted_field(file_id, record_id, name, value, confidence, page, bbox, validation[], review_state)`, `column_map(tenant, header, field, confirmed_by)`.

## Verification states
Extracted values are proposals until validation passes or a human confirms. Arithmetic-consistent plus valid-checksum fields are marked **Verified** for the data, not for the law.

## Human gate
Accounts executive confirms low-trust fields against the image. Confirmed fields are stored with the image reference for the evidence pack (06).

## Eval metrics and targets (placeholders)
- Field-level accuracy by field (GSTIN, number, date, taxable, tax heads, total) on synthetic invoice renders and on a small hand-collected set of photos with various noise (blur, tilt, folded, bilingual).
- Trust calibration: the share of wrong fields caught by the review route at a fixed review budget (miss rate versus review rate curve).
- Column mapping accuracy on unseen Excel layouts.
- Baselines: classic OCR plus regex, and the vision model alone with no validation.
- Cost per invoice and latency per tenant model slot.

## Failure modes
- Hallucinated fields on blurry photos: arithmetic and checksum validation, plus review of anything inconsistent.
- Handwriting and regional scripts: reported as a limit, not hidden.
- Privacy: images stay in the tenant's store; only the tenant's chosen provider sees them, which the settings screen states.

## Out of scope
Training an OCR model, document classification beyond purchase invoices and notices, handwritten ledgers.

## Assumptions to verify
That the tenant's chosen vision model supports image input (capability check in 07); the test photo set is created by the project owner with fictional invoices only.
