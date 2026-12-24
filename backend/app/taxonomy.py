"""The cause taxonomy (spec 01): one short, unambiguous description per cause class."""

BRANCHES = {
    "SUP": {
        "SUP_LATE_FILING": "The supplier has not filed (or filed after the cut-off) the return that reports this invoice, so it is absent from the portal this month.",
        "SUP_QRMP_NO_IFF": "The supplier files quarterly and did not upload this invoice through the optional monthly facility, so it appears only at quarter end.",
        "SUP_CANCELLED": "The supplier's registration is cancelled or suspended, so the invoice cannot flow through.",
        "SUP_B2C_MISREPORT": "The supplier reported this B2B sale as a sale to an unregistered consumer, so it is not in our credit data.",
        "SUP_TAX_UNPAID": "The supplier reported the invoice but has not paid the tax on it.",
        "SUP_NO_IRN": "A required e-invoice number is missing, so the invoice does not reach the portal.",
    },
    "INV": {
        "INV_WRONG_GSTIN": "The invoice carries a wrong or mistyped GSTIN for the supplier or for us.",
        "INV_NUMBER_FORMAT": "The same invoice is recorded with a differently written number (zeros, separators, case, year part).",
        "INV_DUPLICATE": "The invoice is recorded twice on one side.",
        "INV_VALUE_DIFF": "Both sides have the invoice but the taxable value or tax amount differs.",
    },
    "BUY": {
        "BUY_MANUAL_ENTRY": "Our own data entry mistake in the books (typo in number, amount or party).",
        "BUY_PARTIAL_INVNO": "Our books hold only part of the supplier's invoice number.",
        "BUY_LATE_BOOKING": "We booked the invoice in a later month than the supplier reported it.",
        "BUY_PAYDATE_AS_INVDATE": "We recorded the payment date where the invoice date belongs.",
        "BUY_BULK_JOURNAL": "Several supplier invoices were booked as one combined journal entry.",
    },
    "TIM": {
        "TIM_MONTH_END_NEXT": "An invoice dated at month end was reported by the supplier in the next period.",
        "TIM_ICEGATE_DATE": "An import's date differs between the customs record and our books.",
        "TIM_16_4_LAPSED": "The time limit for claiming credit on this invoice has passed or is about to.",
        "TIM_PERIOD_MISMATCH": "Both sides have the invoice but in different tax periods.",
    },
    "ELG": {
        "ELG_BLOCKED_17_5": "The credit is blocked by law for this kind of purchase.",
        "ELG_MIXED_USE": "The purchase is used for both taxable and exempt supplies, so only part of the credit is allowed.",
        "ELG_180_DAY": "The supplier has not been paid within 180 days, so the credit must be reversed.",
        "ELG_RCM": "The tax is payable by us under reverse charge, so there is no supplier-reported credit to match.",
        "ELG_IMPORT": "This is an import of goods or services whose credit follows customs or reverse-charge records.",
        "ELG_ISD_BRANCH": "The credit belongs to another branch or must be distributed through an input service distributor.",
        "ELG_ECOM_NO_GSTIN": "The purchase was made through an e-commerce operator and the seller's GSTIN is not on the invoice.",
    },
    "PRT": {
        "PRT_IMS_DEEMED_ACCEPT": "An item on the portal's invoice management screen was left untouched and is treated as accepted.",
        "PRT_CREDIT_NOTE_FORCED": "A supplier credit note reduces our credit and could not be held pending.",
    },
}
CLASSES = {c: d for g in BRANCHES.values() for c, d in g.items()}
UNKNOWN = "There is not enough evidence to name a cause. Choose this rather than guess."

