"""Plain next-step text per cause. Advice about what to do in the software and with the supplier, never a statement of law:
anything that depends on a law value says to look it up in the rule table."""

ACTIONS = {
    "SUP_LATE_FILING": "Ask the supplier to file their return, and hold the claim until the invoice appears.",
    "SUP_QRMP_NO_IFF": "Ask the supplier to upload the invoice through the monthly facility, or wait for their quarter-end filing.",
    "SUP_CANCELLED": "Check the supplier's registration status on the portal before claiming; raise with the CA if it is cancelled.",
    "SUP_B2C_MISREPORT": "Ask the supplier to amend the sale from consumer to business with our GSTIN.",
    "SUP_TAX_UNPAID": "Ask the supplier to confirm the tax on this invoice was paid; hold the claim until they do.",
    "SUP_NO_IRN": "Ask the supplier for the e-invoice number or a corrected e-invoice.",
    "INV_WRONG_GSTIN": "Compare the GSTIN on the invoice with the supplier master; correct the books or ask for a corrected invoice.",
    "INV_NUMBER_FORMAT": "Open the review queue and confirm or reject the proposed pair.",
    "INV_DUPLICATE": "Check whether the invoice was booked twice; remove the extra entry from the books.",
    "INV_VALUE_DIFF": "Compare the invoice with both records; correct the books or ask the supplier to amend.",
    "BUY_MANUAL_ENTRY": "Correct the entry in the books and re-run matching.",
    "BUY_PARTIAL_INVNO": "Replace the partial number in the books with the full number from the invoice.",
    "BUY_LATE_BOOKING": "Book the invoice in the month the supplier reported it, or move the claim to the matching month.",
    "BUY_PAYDATE_AS_INVDATE": "Replace the payment date in the books with the invoice date.",
    "BUY_BULK_JOURNAL": "Split the combined journal into one entry per supplier invoice.",
    "TIM_MONTH_END_NEXT": "Match against next month's portal data and carry the item forward.",
    "TIM_ICEGATE_DATE": "Check the customs record date against the books and correct whichever is wrong.",
    "TIM_16_4_LAPSED": "Look up the claim deadline in the rule table; send to the CA, since it is not yet verified.",
    "TIM_PERIOD_MISMATCH": "Check which month each side reports the invoice in, and carry forward as needed.",
    "ELG_BLOCKED_17_5": "Look up the blocked-credit list in the rule table; send to the CA, since it is not yet verified.",
    "ELG_MIXED_USE": "Split the credit between taxable and exempt use; send to the CA for the method.",
    "ELG_180_DAY": "Check the payment status of this invoice against the payment rule in the rule table.",
    "ELG_RCM": "Treat as reverse charge: record the liability and check the rule table for the rate.",
    "ELG_IMPORT": "Match against the customs record, not the supplier's return.",
    "ELG_ISD_BRANCH": "Check which branch holds the credit and whether it must be distributed.",
    "ELG_ECOM_NO_GSTIN": "Ask the e-commerce operator for the seller's GSTIN before claiming.",
    "PRT_IMS_DEEMED_ACCEPT": "Review the item on the invoice management screen before the cut-off and accept, reject or hold it.",
    "PRT_CREDIT_NOTE_FORCED": "Review the supplier credit note and reverse the credit it removes.",
    "UNKNOWN": "No cause could be named. A person needs to look at this one.",
}

# When the invoice is simply not on the portal, what to do depends on whether the supplier reported anything this month.
MISSING = {
    "in_2b": "This supplier reported other invoices this month but not this one. Check that you received the goods and the bill is right, then ask them to add it.",
    "absent": "Nothing from this supplier is on the portal this month. Check that you received the goods and that their GSTIN is right, then ask them whether they have filed.",
}
