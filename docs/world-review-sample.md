# World review sample

Synthetic data. Please check each class description and each example before anything is scored against this world.
Mark anything that looks wrong or unrealistic; that is the point of this sheet.

## SUP_LATE_FILING

The supplier has not filed (or filed after the cut-off) the return that reports this invoice, so it is absent from the portal this month.

- Books: BVL/26-27/0216 dated 01-06-2026, taxable 8672.00, ledger Raw materials, narration “Raw materials purchase”
- Books: ZDN00213 dated 01-06-2026, taxable 59428.00, ledger Packing materials, narration “Packing materials purchase”

## SUP_QRMP_NO_IFF

The supplier files quarterly and did not upload this invoice through the optional monthly facility, so it appears only at quarter end.

- Books: HOW00055 dated 05-07-2026, taxable 24964.50, ledger Office supplies, narration “Office supplies purchase”
- Books: IQR/26-27/0285 dated 19-07-2026, taxable 12801.25, ledger Packing materials, narration “Packing materials purchase”

## SUP_CANCELLED

The supplier's registration is cancelled or suspended, so the invoice cannot flow through.

- Books: TJB00249 dated 13-06-2026, taxable 5694.50, ledger Raw materials, narration “Raw materials purchase”
- Books: TJB00250 dated 19-06-2026, taxable 5348.25, ledger Freight, narration “Freight purchase”

## SUP_B2C_MISREPORT

The supplier reported this B2B sale as a sale to an unregistered consumer, so it is not in our credit data.

- Books: OLL/26-27/0296 dated 07-06-2026, taxable 4505.50, ledger Repairs and maintenance, narration “Repairs and maintenance purchase”
- Books: INV-166 dated 10-06-2026, taxable 4612.00, ledger Repairs and maintenance, narration “Repairs and maintenance purchase”

## SUP_TAX_UNPAID

The supplier reported the invoice but has not paid the tax on it.

- Books: EVS00159 dated 16-06-2026, taxable 7712.00, ledger Office supplies, narration “Office supplies purchase”
  - Portal: EVS00159 in period 2026-06
- Books: VSX00071 dated 22-06-2026, taxable 730.25, ledger Office supplies, narration “Office supplies purchase”
  - Portal: VSX00071 in period 2026-06

## SUP_NO_IRN

A required e-invoice number is missing, so the invoice does not reach the portal.

- Books: 26-27/144 dated 11-06-2026, taxable 991327.75, ledger Repairs and maintenance, narration “Repairs and maintenance purchase”
- Books: EVS00162 dated 16-06-2026, taxable 824383.00, ledger Freight, narration “Freight purchase”

## INV_WRONG_GSTIN

The invoice carries a wrong or mistyped GSTIN for the supplier or for us.

- Books: INV-156 dated 11-06-2026, taxable 60171.75, ledger Repairs and maintenance, narration “Repairs and maintenance purchase”
  - Portal: INV-156 in period 2026-06
- Books: HNI/26-27/0235 dated 14-06-2026, taxable 3858.75, ledger Freight, narration “Freight purchase”
  - Portal: HNI/26-27/0235 in period 2026-06

## INV_NUMBER_FORMAT

The same invoice is recorded with a differently written number (zeros, separators, case, year part).

- Books: 26-27/276 dated 01-06-2026, taxable 24518.00, ledger Raw materials, narration “Raw materials purchase”
  - Portal: 276/26-27 in period 2026-06
- Books: UKV00180 dated 01-06-2026, taxable 18494.75, ledger Professional fees, narration “Professional fees purchase”
  - Portal: UKV180 in period 2026-06

## INV_DUPLICATE

The invoice is recorded twice on one side.

- Books: RLG/26-27/0305 dated 12-06-2026, taxable 8932.00, ledger Professional fees, narration “Professional fees purchase”
  - Portal: RLG/26-27/0305 in period 2026-06
- Books: RLG/26-27/0305 dated 12-06-2026, taxable 8932.00, ledger Professional fees, narration “Professional fees purchase”
  - Portal: RLG/26-27/0305 in period 2026-06

## INV_VALUE_DIFF

Both sides have the invoice but the taxable value or tax amount differs.

- Books: UKV00185 dated 01-06-2026, taxable 8525.75, ledger Professional fees, narration “Professional fees purchase”
  - Portal: UKV00185 in period 2026-06
- Books: RLG/26-27/0306 dated 02-06-2026, taxable 72564.00, ledger Office supplies, narration “Office supplies purchase”
  - Portal: RLG/26-27/0306 in period 2026-06

## BUY_MANUAL_ENTRY

Our own data entry mistake in the books (typo in number, amount or party).

- Books: OED07287 dated 05-06-2026, taxable 5138.00, ledger Raw materials, narration “Keyed by hand”
  - Portal: OED00287 in period 2026-06
- Books: RVV/28-27/0139 dated 06-06-2026, taxable 13354.00, ledger Office supplies, narration “Keyed by hand”
  - Portal: RVV/26-27/0139 in period 2026-06

## BUY_PARTIAL_INVNO

Our books hold only part of the supplier's invoice number.

- Books: 0014 dated 02-06-2026, taxable 7841.50, ledger Packing materials, narration “Packing materials purchase”
  - Portal: OFO/26-27/0014 in period 2026-06
- Books: 280 dated 04-06-2026, taxable 6102.00, ledger Professional fees, narration “Professional fees purchase”
  - Portal: 26-27/280 in period 2026-06

## BUY_LATE_BOOKING

We booked the invoice in a later month than the supplier reported it.

- Books: INV-187 dated 03-06-2026, taxable 85331.00, ledger Office supplies, narration “Office supplies purchase”
  - Portal: INV-187 in period 2026-06
- Books: IQR/26-27/0258 dated 08-06-2026, taxable 8495.00, ledger Packing materials, narration “Packing materials purchase”
  - Portal: IQR/26-27/0258 in period 2026-06

## BUY_PAYDATE_AS_INVDATE

We recorded the payment date where the invoice date belongs.

- Books: HOW00040 dated 09-07-2026, taxable 11955.00, ledger Freight, narration “Freight purchase”
  - Portal: HOW00040 in period 2026-06
- Books: RIW00020 dated 11-07-2026, taxable 6899.00, ledger Freight, narration “Freight purchase”
  - Portal: RIW00020 in period 2026-06

## BUY_BULK_JOURNAL

Several supplier invoices were booked as one combined journal entry.

- Books: BULK/CXD/2 dated 10-06-2026, taxable 61182.25, ledger Raw materials, narration “Journal entry for the month's supplier invoices”
- Books: BULK/MBF/1 dated 21-06-2026, taxable 97527.00, ledger Repairs and maintenance, narration “Journal entry for the month's supplier invoices”

## TIM_MONTH_END_NEXT

An invoice dated at month end was reported by the supplier in the next period.

- Books: 26-27/49 dated 29-06-2026, taxable 27370.25, ledger Freight, narration “Freight purchase”
  - Portal: 26-27/49 in period 2026-07
- Books: BHJ00088 dated 29-06-2026, taxable 3395.00, ledger Repairs and maintenance, narration “Repairs and maintenance purchase”
  - Portal: BHJ00088 in period 2026-07

## TIM_ICEGATE_DATE

An import's date differs between the customs record and our books.

- Books: BOE/7899571 dated 28-06-2026, taxable 11473.50, ledger Imported raw materials, narration “Imported raw materials purchase”
  - Portal: BOE/7899571 in period 2026-07
- Books: BOE/3489465 dated 28-06-2026, taxable 7353.00, ledger Imported raw materials, narration “Imported raw materials purchase”
  - Portal: BOE/3489465 in period 2026-07

## TIM_16_4_LAPSED

The time limit for claiming credit on this invoice has passed or is about to.

- Books: OED00291 dated 28-02-2025, taxable 247203.00, ledger Professional fees, narration “Professional fees purchase”
- Books: 26-27/150 dated 04-03-2025, taxable 41732.75, ledger Professional fees, narration “Professional fees purchase”

## TIM_PERIOD_MISMATCH

Both sides have the invoice but in different tax periods.

- Books: EVS00167 dated 06-06-2026, taxable 3404.75, ledger Packing materials, narration “Packing materials purchase”
  - Portal: EVS00167 in period 2026-07
- Books: 26-27/50 dated 06-06-2026, taxable 101069.00, ledger Freight, narration “Freight purchase”
  - Portal: 26-27/50 in period 2026-07

## ELG_BLOCKED_17_5

The credit is blocked by law for this kind of purchase.

- Books: 26-27/205 dated 01-06-2026, taxable 2270.00, ledger Club membership, narration “Club membership purchase”
  - Portal: 26-27/205 in period 2026-06
- Books: RCZ00233 dated 08-06-2026, taxable 82133.50, ledger Club membership, narration “Club membership purchase”
  - Portal: RCZ00233 in period 2026-06

## ELG_MIXED_USE

The purchase is used for both taxable and exempt supplies, so only part of the credit is allowed.

- Books: 26-27/53 dated 06-06-2026, taxable 22988.25, ledger Common inputs (taxable and exempt use), narration “Common inputs (taxable and exempt use) purchase”
  - Portal: 26-27/53 in period 2026-06
- Books: 26-27/252 dated 13-06-2026, taxable 7477.50, ledger Common inputs (taxable and exempt use), narration “Common inputs (taxable and exempt use) purchase”
  - Portal: 26-27/252 in period 2026-06

## ELG_180_DAY

The supplier has not been paid within 180 days, so the credit must be reversed.

- Books: INV-234 dated 19-11-2025, taxable 50386.50, ledger Repairs and maintenance, narration “Repairs and maintenance purchase”
  - Portal: INV-234 in period 2026-06
- Books: INV-236 dated 26-11-2025, taxable 14834.50, ledger Freight, narration “Freight purchase”
  - Portal: INV-236 in period 2026-06

## ELG_RCM

The tax is payable by us under reverse charge, so there is no supplier-reported credit to match.

- Books: VSX00076 dated 08-06-2026, taxable 20517.00, ledger Freight (GTA), narration “Reverse charge purchase from an unregistered supplier”
- Books: RIW00021 dated 17-06-2026, taxable 12474.25, ledger Legal fees, narration “Reverse charge purchase from an unregistered supplier”

## ELG_IMPORT

This is an import of goods or services whose credit follows customs or reverse-charge records.

- Books: BOE/6548653 dated 16-06-2026, taxable 66700.00, ledger Imported raw materials, narration “Bill of entry”
- Books: BOE/9289254 dated 17-06-2026, taxable 1263.50, ledger Imported raw materials, narration “Bill of entry”

## ELG_ISD_BRANCH

The credit belongs to another branch or must be distributed through an input service distributor.

- Books: YSG00192 dated 12-06-2026, taxable 24861.50, ledger Freight, narration “Freight purchase”
- Books: 26-27/69 dated 17-06-2026, taxable 246434.75, ledger Freight, narration “Freight purchase”

## ELG_ECOM_NO_GSTIN

The purchase was made through an e-commerce operator and the seller's GSTIN is not on the invoice.

- Books: ORD-565-5878 dated 07-06-2026, taxable 11479.25, ledger Marketplace purchases, narration “Marketplace order, seller GSTIN not on invoice”
- Books: ORD-907-5807 dated 08-06-2026, taxable 8648.50, ledger Marketplace purchases, narration “Marketplace order, seller GSTIN not on invoice”

## PRT_IMS_DEEMED_ACCEPT

An item on the portal's invoice management screen was left untouched and is treated as accepted.

- Books: 26-27/173 dated 08-06-2026, taxable 3096.25, ledger Repairs and maintenance, narration “Repairs and maintenance purchase”
  - Portal: 26-27/173 in period 2026-06
- Books: INV-259 dated 12-06-2026, taxable 18878.25, ledger Repairs and maintenance, narration “Repairs and maintenance purchase”
  - Portal: INV-259 in period 2026-06

## PRT_CREDIT_NOTE_FORCED

A supplier credit note reduces our credit and could not be held pending.

- Portal-only record: {'ctin': '07NVDBQ3593N1ZC', 'inum': 'CN-22', 'period': '2026-06', 'doc_type': 'credit_note'}
  - Portal: CN-22 in period 2026-06
- Portal-only record: {'ctin': '27FWPHW5543F1Z9', 'inum': 'CN-93', 'period': '2026-06', 'doc_type': 'credit_note'}
  - Portal: CN-93 in period 2026-06

