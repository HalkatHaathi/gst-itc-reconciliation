# Flow prompts: invoices that arrive on WhatsApp

Generated from `invoices/cases.json`, so every number in a prompt is the number the app is scored against.

**How to use**
1. In Flow open a new project, choose *Create Image*, aspect ratio 3:4 (9:16 for P05, P18), 4 outputs per prompt.
2. Paste one prompt, pick the output you want, download it as PNG, and save it as `testdata/invoices/img/<id>.png` (for example `P02.png`).
3. **Open every image and check the digits.** Image models drop and swap characters, and that is itself a useful test, but the truth file says what you *asked* for. Where the picture shows something else, edit that case in `cases.json` to what is printed before you score, or keep it as a deliberate misread.
4. Run `python3 testdata/e2e.py --photos` (needs a vision model slot set up for the tenant, see README).

Order: P01 to P05 are the everyday cases, P06 to P15 are hostile layouts, P16 to P22 test what the app should refuse.

## P01 · tax_invoice · scan

Expect: **clean**. In 2B: yes.

```text
A flat, evenly lit flatbed-scanner image of the sheet on a plain white background, perfectly straight, sharp, no shadows. The document is an Indian TAX INVOICE, portrait A4, printed in black with simple lines. Header: 'Balaji Bolt & Nut Stores', address 'Plot 14, Industrial Estate, Pune 411019, Maharashtra', GSTIN: 27PFDPB1990M1ZW. Right side: 'Invoice No: INV-49' and 'Date: 06-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: 1. MS angle 40x40x5 mm, HSN 7216, 77 Kg, rate 60.00, amount 4,620.00; 2. MS hex bolt M12 x 60 zinc plated, HSN 7318, 30 Nos, rate 9.00, amount 270.00. Totals block: 'Taxable value 4,890.00', 'CGST @9% 440.10', 'SGST @9% 440.10', 'Round off -0.20', 'Grand total ₹ 5,770.00', 'Amount in words: Five Thousand Seven Hundred Seventy Rupees Only'. Footer: 'For Balaji Bolt & Nut Stores' with a signature scrawl and 'Authorised Signatory'. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P02 · tax_invoice · desk

Expect: **clean**. In 2B: yes.

```text
A smartphone photo taken from above at a slight angle of the sheet lying on a worn wooden office desk, warm tungsten lamp light, a slight tilt of about 8 degrees, a pen and a steel paperweight at the edge, mild perspective distortion. The document is an Indian TAX INVOICE, portrait A4, printed in black with simple lines. Header: 'Gujarat Packwell Industries', address 'Survey 81, Highway Side, Ahmedabad 380015, Gujarat', GSTIN: 24JVCPG5768L1Z1. Right side: 'Invoice No: FKK/26-27/0012' and 'Date: 08-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: 1. BOPP tape 48 mm x 100 m, HSN 3919, 68 Roll, rate 67.00, amount 4,556.00; 2. LDPE bag 12x18 in, HSN 3923, 80 Kg, rate 149.00, amount 11,920.00. Totals block: 'Taxable value 16,476.00', 'IGST @18% 2,965.68', 'Round off +0.32', 'Grand total ₹ 19,442.00', 'Amount in words: Nineteen Thousand Four Hundred Forty Two Rupees Only'. Footer: 'For Gujarat Packwell Industries' with a signature scrawl and 'Authorised Signatory'. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P03 · tax_invoice · crumpled

Expect: **review: low trust on amounts**. In 2B: yes.

```text
A smartphone photo of a badly crumpled and re-flattened sheet, deep creases running through the amount column and the totals, harsh side light casting hard shadows, a corner folded over. The document is an Indian TAX INVOICE, portrait A4, printed in black with simple lines. Header: 'Sri Lakshmi Electricals', address 'Survey 81, Highway Side, Chennai 600032, Tamil Nadu', GSTIN: 33APJPS7791A1ZO. Right side: 'Invoice No: 26-27/11' and 'Date: 16-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: 1. LED batten 20W, HSN 9405, 48 Nos, rate 289.00, amount 13,872.00; 2. PVC insulated copper wire 2.5 sq mm, HSN 8544, 28 Coil, rate 1,727.00, amount 48,356.00. Totals block: 'Taxable value 62,228.00', 'IGST @18% 11,201.04', 'Round off -0.04', 'Grand total ₹ 73,429.00', 'Amount in words: Seventy Three Thousand Four Hundred Twenty Nine Rupees Only'. Footer: 'For Sri Lakshmi Electricals' with a signature scrawl and 'Authorised Signatory'. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P04 · tax_invoice · blurry

Expect: **review: unreadable or low trust**. In 2B: yes.

```text
A hurried handheld smartphone photo in a dim godown, noticeable motion blur, grainy low-light noise, the paper slightly curved, a bit out of focus at one side. The document is an Indian TAX INVOICE, portrait A4, printed in black with simple lines. Header: 'Mahavir Paper Mart', address 'Gala 22, Udyog Nagar, Pune 411019, Maharashtra', GSTIN: 27KDDPM6739L1ZR. Right side: 'Invoice No: SBP00045' and 'Date: 12-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: 1. Safety gloves cotton, HSN 6116, 11 Pair, rate 38.00, amount 418.00; 2. Industrial enamel paint 20 L, HSN 3208, 12 Drum, rate 5,160.00, amount 61,920.00. Totals block: 'Taxable value 62,338.00', 'CGST @9% 5,610.42', 'SGST @9% 5,610.42', 'Round off +0.16', 'Grand total ₹ 73,559.00', 'Amount in words: Seventy Three Thousand Five Hundred Fifty Nine Rupees Only'. Footer: 'For Mahavir Paper Mart' with a signature scrawl and 'Authorised Signatory'. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P05 · tax_invoice · whatsapp

Expect: **clean or review: small text in a screenshot**. In 2B: yes.

```text
A phone screenshot of a WhatsApp chat on a green-tinted chat background: an incoming forwarded image bubble containing a photo of the invoice, small and slightly compressed, with the label 'Forwarded', the time '11:42 am' and two grey ticks, a text bubble underneath saying 'bhai bill bhej diya check kar lo'. The document is an Indian TAX INVOICE, portrait A4, printed in black with simple lines. Header: 'Chauhan Tools Centre', address 'Plot 14, Industrial Estate, New Delhi 110020, Delhi', GSTIN: 07WGWPC8580P1ZR. Right side: 'Invoice No: 96' and 'Date: 13-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: 1. MS hex bolt M12 x 60 zinc plated, HSN 7318, 72 Nos, rate 8.00, amount 576.00; 2. MS angle 40x40x5 mm, HSN 7216, 55 Kg, rate 61.00, amount 3,355.00. Totals block: 'Taxable value 3,931.00', 'IGST @18% 707.58', 'Round off +0.42', 'Grand total ₹ 4,639.00', 'Amount in words: Four Thousand Six Hundred Thirty Nine Rupees Only'. Footer: 'For Chauhan Tools Centre' with a signature scrawl and 'Authorised Signatory'. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P06 · handwritten_cash_memo · carbon

Expect: **review: handwriting is a stated limit**. In 2B: yes.

```text
A smartphone photo of a duplicate carbon-copy bill book page with the bound spine on the left, faint blue carbon print, entries filled in by hand with a blue ball pen, a few overwritten digits. The document is an Indian CASH / CREDIT MEMO, portrait A4, printed in black with simple lines. Header: 'Royal Colour Chemicals', address 'Gala 22, Udyog Nagar, Ahmedabad 380015, Gujarat', GSTIN: 24JNKPR6837B1ZN. Right side: 'Invoice No: SI/26/92' and 'Date: 06-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: 1. Industrial enamel paint 20 L, HSN 3208, 78 Drum, rate 5,147.00, amount 4,01,466.00; 2. A4 copier paper 75 gsm, HSN 4802, 7 Ream, rate 227.00, amount 1,589.00. Totals block: 'Taxable value 4,03,055.00', 'IGST @18% 72,549.90', 'Round off +0.10', 'Grand total ₹ 4,75,605.00', 'Amount in words: Four Lakh Seventy Five Thousand Six Hundred Five Rupees Only'. Footer: 'For Royal Colour Chemicals' with a signature scrawl and 'Authorised Signatory'. Printed form with handwritten entries in blue ink: the invoice number, date, items, amounts and total are handwritten; the supplier name and GSTIN are rubber-stamped. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P07 · thermal_receipt · thermal

Expect: **review likely: faded print**. In 2B: yes.

```text
A close photo of a narrow thermal-paper receipt held between two fingers, curled and slightly faded grey print, a rubber-stamped GSTIN, shop counter blurred behind. The document is an Indian TAX INVOICE, printed in black with simple lines. Header: 'Vijay Hardware Mart', address 'Survey 81, Highway Side, Pune 411019, Maharashtra', GSTIN: 27AYZPV9869Y1ZW. Right side: 'Invoice No: 35' and 'Date: 21-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. 1. Welding rod 3.15 mm, HSN 8311, 21 Box, rate 533.00, amount 11,193.00. Totals block: 'Taxable value 11,193.00', 'CGST @9% 1,007.37', 'SGST @9% 1,007.37', 'Round off +0.26', 'Grand total ₹ 13,208.00', 'Amount in words: Thirteen Thousand Two Hundred Eight Rupees Only'. Footer: 'For Vijay Hardware Mart' with a signature scrawl and 'Authorised Signatory'. Single-column narrow receipt layout instead of a table. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P08 · page1_of_2 · desk

Expect: **review: totals are on page 2**. In 2B: yes.

```text
A smartphone photo taken from above at a slight angle of the sheet lying on a worn wooden office desk, warm tungsten lamp light, a slight tilt of about 8 degrees, a pen and a steel paperweight at the edge, mild perspective distortion. The document is an Indian TAX INVOICE, portrait A4, printed in black with simple lines. Header: 'Sagar Lubricants & Oils', address 'Survey 81, Highway Side, Bengaluru 560058, Karnataka', GSTIN: 29LKDPS5865P1ZS. Right side: 'Invoice No: INV-30' and 'Date: 15-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: 1. Hydraulic oil 68 grade 210 L, HSN 2710, 15 Drum, rate 16,595.00, amount 2,48,925.00; 2. Gear oil 90 grade 20 L, HSN 2710, 22 Drum, rate 3,585.00, amount 78,870.00; 3. Grease lithium 18 kg, HSN 2710, 54 Pail, rate 2,383.00, amount 1,28,682.00. This is PAGE 1 of 2 only. Show the header and the item table, and end with the words 'Continued on next page'. Do not show any taxable value, tax or total anywhere on this page. Footer: 'For Sagar Lubricants & Oils' with a signature scrawl and 'Authorised Signatory'. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P09 · page2_of_2 · desk

Expect: **review: no invoice lines, only totals**. In 2B: no.

```text
A smartphone photo taken from above at a slight angle of the sheet lying on a worn wooden office desk, warm tungsten lamp light, a slight tilt of about 8 degrees, a pen and a steel paperweight at the edge, mild perspective distortion. The sheet is the SECOND and last page of an Indian TAX INVOICE, portrait. At the very top, small text: 'Invoice No: INV-30 (continued)' and 'Page 2 of 2'. There is no item table and no supplier address block on this page, only the totals block: 'Taxable value 4,56,477.00', 'IGST @18% 82,165.86', 'Round off +0.14', 'Grand total ₹ 5,38,643.00', 'Amount in words: Five Lakh Thirty Eight Thousand Six Hundred Forty Three Rupees Only'. Footer: 'For Sagar Lubricants & Oils' with a signature scrawl and 'Authorised Signatory'. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P10 · e_invoice_qr · desk

Expect: **clean**. In 2B: yes.

```text
A smartphone photo taken from above at a slight angle of the sheet lying on a worn wooden office desk, warm tungsten lamp light, a slight tilt of about 8 degrees, a pen and a steel paperweight at the edge, mild perspective distortion. The document is an Indian TAX INVOICE, portrait A4, printed in black with simple lines. Header: 'Pushpa Safety Equipments', address 'Plot 14, Industrial Estate, Pune 411019, Maharashtra', GSTIN: 27UBDPP3656W1Z2. Right side: 'Invoice No: DDB/26-27/0023' and 'Date: 22-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: 1. Safety gloves cotton, HSN 6116, 43 Pair, rate 26.00, amount 1,118.00; 2. A4 copier paper 75 gsm, HSN 4802, 67 Ream, rate 230.00, amount 15,410.00; 3. Industrial enamel paint 20 L, HSN 3208, 26 Drum, rate 4,313.00, amount 1,12,138.00. Totals block: 'Taxable value 1,28,666.00', 'CGST @9% 11,579.94', 'SGST @9% 11,579.94', 'Round off +0.12', 'Grand total ₹ 1,51,826.00', 'Amount in words: One Lakh Fifty One Thousand Eight Hundred Twenty Six Rupees Only'. Footer: 'For Pushpa Safety Equipments' with a signature scrawl and 'Authorised Signatory'. Include a printed QR code at the top right and the lines 'IRN: 9f1c...e4a2 (64 hex characters)', 'Ack No: 112610004455', 'Ack Date: 22-11-2026'. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P11 · igst_interstate · desk

Expect: **clean**. In 2B: yes.

```text
A smartphone photo taken from above at a slight angle of the sheet lying on a worn wooden office desk, warm tungsten lamp light, a slight tilt of about 8 degrees, a pen and a steel paperweight at the edge, mild perspective distortion. The document is an Indian TAX INVOICE, portrait A4, printed in black with simple lines. Header: 'Hindustan Wire Rope Co.', address 'Survey 81, Highway Side, Kolkata 700091, West Bengal', GSTIN: 19TMWPH5951A1Z9. Right side: 'Invoice No: 26-27/59' and 'Date: 24-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: 1. MS angle 40x40x5 mm, HSN 7216, 70 Kg, rate 64.00, amount 4,480.00; 2. Welding rod 3.15 mm, HSN 8311, 17 Box, rate 510.00, amount 8,670.00. Totals block: 'Taxable value 13,150.00', 'IGST @18% 2,367.00', 'Grand total ₹ 15,517.00', 'Amount in words: Fifteen Thousand Five Hundred Seventeen Rupees Only'. Footer: 'For Hindustan Wire Rope Co.' with a signature scrawl and 'Authorised Signatory'. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P12 · multi_rate · desk

Expect: **clean**. In 2B: yes.

```text
A smartphone photo taken from above at a slight angle of the sheet lying on a worn wooden office desk, warm tungsten lamp light, a slight tilt of about 8 degrees, a pen and a steel paperweight at the edge, mild perspective distortion. The document is an Indian TAX INVOICE, portrait A4, printed in black with simple lines. Header: 'Shiv Shakti Plastic Works', address 'Shop 3, Market Road, Pune 411019, Maharashtra', GSTIN: 27NNHPS7897Y1ZQ. Right side: 'Invoice No: HEF00079' and 'Date: 05-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: 1. 5-ply corrugated box 450x300x250, HSN 4819, 77 Nos, rate 62.00, amount 4,774.00, GST 18%; 2. LDPE bag 12x18 in, HSN 3923, 20 Kg, rate 144.00, amount 2,880.00, GST 5%. Totals block: 'Taxable value 7,654.00', 'CGST @9% 429.66', 'SGST @9% 429.66', 'CGST @2.5% 72.00', 'SGST @2.5% 72.00', 'Round off -0.32', 'Grand total ₹ 8,657.00', 'Amount in words: Eight Thousand Six Hundred Fifty Seven Rupees Only'. Footer: 'For Shiv Shakti Plastic Works' with a signature scrawl and 'Authorised Signatory'. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P13 · tax_invoice · stamp

Expect: **review: stamp over the number**. In 2B: yes.

```text
A smartphone photo on a desk of the sheet with a round blue company rubber stamp overlapping the invoice number area and a scribbled signature crossing the total, some ink bleed. The document is an Indian TAX INVOICE, portrait A4, printed in black with simple lines. Header: 'National Pipe Fittings', address 'Gala 22, Udyog Nagar, Hyderabad 500081, Telangana', GSTIN: 36AAJPN9866S1ZD. Right side: 'Invoice No: SI/26/21' and 'Date: 06-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: 1. MS hex bolt M12 x 60 zinc plated, HSN 7318, 38 Nos, rate 9.00, amount 342.00; 2. Welding rod 3.15 mm, HSN 8311, 23 Box, rate 524.00, amount 12,052.00. Totals block: 'Taxable value 12,394.00', 'IGST @18% 2,230.92', 'Round off +0.08', 'Grand total ₹ 14,625.00', 'Amount in words: Fourteen Thousand Six Hundred Twenty Five Rupees Only'. Footer: 'For National Pipe Fittings' with a signature scrawl and 'Authorised Signatory'. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P14 · tax_invoice · cropped

Expect: **review: totals cut off**. In 2B: yes.

```text
A smartphone photo where the bottom third of the sheet is cut off by the frame edge, so the totals block is not visible, the top and middle are sharp. The document is an Indian TAX INVOICE, portrait A4, printed in black with simple lines. Header: 'Balaji Bolt & Nut Stores', address 'Plot 14, Industrial Estate, Pune 411019, Maharashtra', GSTIN: 27PFDPB1990M1ZW. Right side: 'Invoice No: INV-54' and 'Date: 23-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: 1. Welding rod 3.15 mm, HSN 8311, 30 Box, rate 485.00, amount 14,550.00; 2. MS angle 40x40x5 mm, HSN 7216, 16 Kg, rate 71.00, amount 1,136.00; 3. MS hex bolt M12 x 60 zinc plated, HSN 7318, 47 Nos, rate 9.00, amount 423.00. Totals block: 'Taxable value 16,109.00', 'CGST @9% 1,449.81', 'SGST @9% 1,449.81', 'Round off +0.38', 'Grand total ₹ 19,009.00', 'Amount in words: Nineteen Thousand Nine Rupees Only'. Footer: 'For Balaji Bolt & Nut Stores' with a signature scrawl and 'Authorised Signatory'. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P15 · gujarati_bilingual · desk

Expect: **clean or review: Gujarati header**. In 2B: yes.

```text
A smartphone photo taken from above at a slight angle of the sheet lying on a worn wooden office desk, warm tungsten lamp light, a slight tilt of about 8 degrees, a pen and a steel paperweight at the edge, mild perspective distortion. The document is an Indian TAX INVOICE, portrait A4, printed in black with simple lines. Header: 'Gujarat Packwell Industries', address 'Survey 81, Highway Side, Ahmedabad 380015, Gujarat', GSTIN: 24JVCPG5768L1Z1. Right side: 'Invoice No: FKK/26-27/0015' and 'Date: 14-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: 1. LDPE bag 12x18 in, HSN 3923, 2 Kg, rate 121.00, amount 242.00; 2. BOPP tape 48 mm x 100 m, HSN 3919, 44 Roll, rate 75.00, amount 3,300.00. Totals block: 'Taxable value 3,542.00', 'IGST @18% 637.56', 'Round off +0.44', 'Grand total ₹ 4,180.00', 'Amount in words: Four Thousand One Hundred Eighty Rupees Only'. Footer: 'For Gujarat Packwell Industries' with a signature scrawl and 'Authorised Signatory'. The shop name is also printed in Gujarati script above the English name, and the column headings are bilingual Gujarati and English. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P16 · bill_of_supply · desk

Expect: **review: no GSTIN, no tax**. In 2B: no.

```text
A smartphone photo taken from above at a slight angle of the sheet lying on a worn wooden office desk, warm tungsten lamp light, a slight tilt of about 8 degrees, a pen and a steel paperweight at the edge, mild perspective distortion. The document is an Indian BILL OF SUPPLY, portrait A4, printed in black with simple lines. Header: 'Sri Lakshmi Electricals', address 'Survey 81, Highway Side, Chennai 600032, Tamil Nadu'. Right side: 'Invoice No: 26-27/19' and 'Date: 04-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: 1. MCB 32A double pole, HSN 8536, 50 Nos, rate 516.00, amount 25,800.00; 2. LED batten 20W, HSN 9405, 48 Nos, rate 308.00, amount 14,784.00. Totals block: 'Total ₹ 40,584.00', and the line 'Composition dealer - not eligible to collect tax' with no GSTIN printed for the supplier. Footer: 'For Sri Lakshmi Electricals' with a signature scrawl and 'Authorised Signatory'. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P17 · credit_note · desk

Expect: **review: credit note not netted (OI-009)**. In 2B: yes.

```text
A smartphone photo taken from above at a slight angle of the sheet lying on a worn wooden office desk, warm tungsten lamp light, a slight tilt of about 8 degrees, a pen and a steel paperweight at the edge, mild perspective distortion. The document is an Indian CREDIT NOTE, portrait A4, printed in black with simple lines. Header: 'Mahavir Paper Mart', address 'Gala 22, Udyog Nagar, Pune 411019, Maharashtra', GSTIN: 27KDDPM6739L1ZR. Right side: 'Invoice No: CN/21' and 'Date: 22-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: 1. Industrial enamel paint 20 L, HSN 3208, 57 Drum, rate 4,671.00, amount 2,66,247.00; 2. Safety gloves cotton, HSN 6116, 40 Pair, rate 29.00, amount 1,160.00. Totals block: 'Taxable value 2,67,407.00', 'CGST @9% 24,066.63', 'SGST @9% 24,066.63', 'Round off -0.26', 'Grand total ₹ 3,15,540.00', 'Amount in words: Three Lakh Fifteen Thousand Five Hundred Forty Rupees Only'. Footer: 'For Mahavir Paper Mart' with a signature scrawl and 'Authorised Signatory'. Add the line 'Against invoice no. INV-1042 dated 02-11-2026' and the reason 'Goods returned - damaged'. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P18 · upi_screenshot · desk

Expect: **not an invoice: all fields null**. In 2B: no.

```text
A smartphone screenshot of a fictional UPI payments app called 'PayFast' showing a green tick and 'Payment successful', amount ₹2,879, 'Paid to Chauhan Tools Centre', 'UPI transaction ID 402653979451', 'Nov 14, 2026, 4:18 pm'. Clean modern UI, no real brand logos. Portrait 9:16.
```

## P19 · delivery_challan · desk

Expect: **not a tax invoice: no prices**. In 2B: no.

```text
A smartphone photo taken from above at a slight angle of the sheet lying on a worn wooden office desk, warm tungsten lamp light, a slight tilt of about 8 degrees, a pen and a steel paperweight at the edge, mild perspective distortion. The sheet is an Indian DELIVERY CHALLAN from 'Royal Colour Chemicals', GSTIN 24JNKPR6837B1ZN, challan no. DC/SI/26/101, date 11-11-2026, delivered to Kaveri Hardware & Packaging Pvt Ltd. Table with columns Sr, Description, Qty, Unit and these rows: 1. A4 copier paper 75 gsm, 54 Ream; 2. Industrial enamel paint 20 L, 9 Drum. Footer text: 'Goods sent for job work - not a tax invoice - no value shown'. No prices or tax amounts anywhere. All text sharp and spelled exactly as given.
```

## P20 · proforma_invoice · desk

Expect: **limit: app has no document-type check, a person must reject it**. In 2B: no.

```text
A smartphone photo taken from above at a slight angle of the sheet lying on a worn wooden office desk, warm tungsten lamp light, a slight tilt of about 8 degrees, a pen and a steel paperweight at the edge, mild perspective distortion. The document is an Indian PROFORMA INVOICE, portrait A4, printed in black with simple lines. Header: 'Sagar Lubricants & Oils', address 'Survey 81, Highway Side, Bengaluru 560058, Karnataka', GSTIN: 29LKDPS5865P1ZS. Right side: 'Invoice No: INV-40' and 'Date: 23-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: 1. Grease lithium 18 kg, HSN 2710, 33 Pail, rate 2,741.00, amount 90,453.00; 2. Gear oil 90 grade 20 L, HSN 2710, 38 Drum, rate 3,519.00, amount 1,33,722.00. Totals block: 'Taxable value 2,24,175.00', 'IGST @18% 40,351.50', 'Round off +0.50', 'Grand total ₹ 2,64,527.00', 'Amount in words: Two Lakh Sixty Four Thousand Five Hundred Twenty Seven Rupees Only'. Footer: 'For Sagar Lubricants & Oils' with a signature scrawl and 'Authorised Signatory'. Add the line 'Not a tax invoice - for advance payment only'. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P21 · already_booked_invoice · desk

Expect: **duplicate of a book row already loaded from the register**. In 2B: yes.

```text
A smartphone photo taken from above at a slight angle of the sheet lying on a worn wooden office desk, warm tungsten lamp light, a slight tilt of about 8 degrees, a pen and a steel paperweight at the edge, mild perspective distortion. The document is an Indian TAX INVOICE, portrait A4, printed in black with simple lines. Header: 'Kaveri Cargo Movers', address 'Survey 81, Highway Side, Pune 411019, Maharashtra', GSTIN: 27ZCUPK7539B1ZK. Right side: 'Invoice No: 26-27/282' and 'Date: 03-11-2026'. 'Bill to: Kaveri Hardware & Packaging Pvt Ltd, Unit 7, Bhosari MIDC, Pune 411026, Maharashtra, GSTIN: 27DLTCK9385X1ZY'. Table with columns Sr, Description, HSN, Qty, Rate, Amount; rows: 1. Assorted goods as per order, HSN 7318, 1 Lot, rate 66,377.00, amount 66,377.00. Totals block: 'Taxable value 66,377.00', 'CGST @9% 5,973.93', 'SGST @9% 5,973.93', 'Grand total ₹ 78,324.86', 'Amount in words: Seventy Eight Thousand Three Hundred Twenty Four Rupees Only'. Footer: 'For Kaveri Cargo Movers' with a signature scrawl and 'Authorised Signatory'. Every number, name and code must be crisp and spelled exactly as given, with no extra words, no watermark, no lorem ipsum.
```

## P22 · exact_file_sent_twice

No prompt: upload `P02.png` a second time. Expect: 409 already loaded (same sha256).
