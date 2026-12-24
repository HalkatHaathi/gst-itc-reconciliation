# 0007 Standard rules are used before a CA checks them, and a CA decides for one company

Changes part of [0002](0002-law-is-dated-data-not-code.md). The rest of it stands: law values stay in the dated rule table, and models never state them.

Rules now come in three kinds:

1. **The same for every business.** The value is read from the official text, stored with its page and the day it was read, used at once, and shown as "Standard rule", not checked by a CA.
2. **Depends on the purchase** (a car, staff food, a club). The owner gets one plain question per supplier and the answer is remembered. A model's guess only fills in the form; nothing counts until the owner saves it.
3. **Needs an expert** (reverse charge, imports, a business that also sells exempt goods, any value not traceable to an official page). The amount is shown as "Ask a CA" and kept out of the safe-to-claim figure.

A CA's decision copies the rule to their own company. Before this, one company's CA changed the rule for every company.

Why: a small owner without a CA had no usable answer at all, because every rule waited for a CA who does not exist. Tally and similar products ship standard rules; this does the same but says so on the screen.

Cost: if the law changes and nobody updates `STANDARD` in `backend/app/rules/table.py`, every company without a CA gets the old value. Someone has to re-read the three pages, at least each year after the Finance Act.
