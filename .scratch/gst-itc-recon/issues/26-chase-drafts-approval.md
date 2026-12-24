# 26: Chase message drafts and approval

**What to build:** A small model drafts a message per supplier in the tenant's tone and language (English or Hindi), naming the exact invoices and the ask. The Accounts executive edits and approves, and every step is logged. The system does not send.

**Blocked by:**

- 25 Supplier risk and chase list
- 12 Tenant model settings

**Status:** ready-for-agent

- [x] Wording never states a supplier defaulted unless a verified source says so
- [x] Drafts contain only invoice numbers and amounts the tenant already shares with the supplier
- [x] An automatic check confirms drafts name the right invoices and ask type
- [x] A message log records draft, edit, approval and who

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `suppliers/drafts.py` (template, model rewrite, check), `messages_api.py`, `draft_eval.py`; tables `chase_message`, `chase_message_event`; `chase_setting` gained language (English or Hindi), tone (polite or firm) and sender. Messages block on the `/months/{id}/chase` page: draft, edit, approve, "I copied it to send", with the log under each.
- **Drafting:** a plain template always works and states only the period, each invoice number with its tax amount, and the ask. If the tenant's small model slot is enabled, it is asked to change the tone only; its answer is used only if it passes the same check, otherwise the template is used and the reason is shown. The model is sent the message text only: no GSTIN, risk reasons or feed state.
- **Check (blocks approval):** every invoice number present, the right ask token present and no other ask's token, no number that is not in the facts, no accusation word (default, evade, fraud, cancelled and Hindi equivalents; "cancelled" is allowed only when the supplier's status is Verified as cancelled), and the right script for the language. A cancelled supplier's item gets no draft at all (it is a question for the CA).
- **Humans:** the Accounts executive or Approver edits and approves (a CA cannot). An edit after approval is refused (draft again). A failing draft can be approved only by an Approver with a reason, which is logged. "Copied" records that a person took the text to send; the system sends nothing. Every event is in the message log (who, role, text, note) and in the audit log.
- **Check scored on 400 good drafts and 5 kinds of deliberately damaged ones:** none of the good ones rejected; every damaged one caught (dropped invoice, invented amount, wrong ask, accusation, wrong language).

## Known limits

- No real small model was run, so how real rewrites fare against the check is unknown (a failing rewrite falls back safely). The Hindi templates were written by me and should be read by a Hindi speaker; the rewrite quality in Hindi is untested.
- The check is conservative: any extra number (a reply-by date) fails, and an Approver must override with a reason. Free-text additions in an edit are checked only by the same rules.
- Amounts shown are tax amounts per invoice, not invoice totals. At most 30 invoices are listed per message. The 14th/15th/18th follow-up cadence is not built.
