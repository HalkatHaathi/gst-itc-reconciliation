# Interview script (week 1)

Review status: Not reviewed. A CA or accounts practitioner is asked to review this before it is shared outside the project (see the review request in [brief.md](brief.md)).

Source of the questions: the research document's "Open questions for Week 1 interviews" and its "Checks on this document". Each carries its id. Questions marked *added* are not in the document; they come from what this project built and had to leave open. Anything taken from the document's anecdotes or the Reddit threads is an **Unverified lead**. The four items a CA must settle are **Needs CA**.

Before you start: read the consent line, get a yes, and start the note template. Ask the questions in the order below; skip a group if the person is not the right one for it.

## Consent line (read aloud, then record the answer)

"I am building a practice project on GST credit reconciliation. I would like to take notes on your answers. I will not use your name, your clients' names or any invoice data. I may share anonymised answers, for example 'a CA firm with about 30 clients said ...', with people reviewing the project. You can skip any question and stop at any time. Is that all right?"

Wording is the project owner's choice and is not legal advice.

## Group 1: Size and cost of the problem
What each answer would change: whether the problem is worth solving, and the baseline a pilot has to beat.

- [Q01] How many hours does the reconciliation take per client or per month, from export to filed GSTR-3B?
- [Q02] In a typical month, what share of invoices do not match, and what share of those are resolved before the 20th?
- [Q03] How much ITC is lost or delayed because of unresolved mismatches, in a typical quarter and a bad one?
- [Q04] Which clients get a partial reconciliation or none, and why?

## Group 2: Cause of mismatches
What each answer would change: the order the causes are built and measured in, and the supplier risk score.

- [Q05] What are the top three reasons for mismatches in your clients, ranked by rupees, not by count?
- [Q06] Which suppliers are repeat late filers, and what do you do about them today?
- [Q07] How often do cancelled-supplier or non-existent-supplier cases come up, and what happened?

## Group 3: Data and process
What each answer would change: which input formats matter, and who the human gate is.

- [Q08] Where do the books live (Tally, Zoho, Excel, something else), and how clean is the invoice data when it arrives?
- [Q09] What do clients send, and how late in the month?
- [Q10] How do you decide what to accept, reject or keep pending in IMS, and who decides?

## Group 4: Eligibility and notices
What each answer would change: whether the eligibility checks and the notice support are worth more than matching.

- [Q11] How often do blocked-credit, mixed-use and reverse-charge corrections change the final claim?
- [Q12] Have you received DRC-01C or scrutiny notices, and what caused them?

## Group 5: Tools and trust
What each answer would change: what the product must never do, and whether there is a business at all (not claimed for this project).

- [Q13] What do you use today, what do you pay, and what frustrates you about it?
- [Q14] What would you never let software do without your approval?
- [Q15] If a tool saved you a fixed number of hours a month, what would you do with the time, and what would you pay?

## Group 6: Checks on the document (Needs CA)
What each answer would change: the four rule-table values that ship as Needs CA. Do not rely on a single answer; ask for the source they checked.

- [Q16] Which statements in the research document are wrong, outdated or missing? In particular: the current status of ITC locking in GSTR-3B, the Section 16(4) deadline, and the Section 9(4) status.
- [Q17] *added* What is the current Section 17(5) list, and what applies after September 2025 to the rates? (Needs CA)
- [Q18] *added* What is the e-way bill value threshold, and the number of days to reply to a DRC-01C notice? (Needs CA, both ship as rules with no value)

## Group 7: Added by the build (not in the document)
What each answer would change: items the build left open (see OPEN_ITEMS.md).

- [Q19] *added* Is there a legitimate way to see which suppliers have filed GSTR-1 before the 14th? (The early alert is simulated until this is answered.)
- [Q20] *added* Do you chase suppliers yourselves or leave it to the client, and what wording works? Does chasing change when suppliers file?
- [Q21] *added* If a notice is challenged, which exhibits do you expect in the evidence pack (invoice, 2B row, bank payment, e-way bill or delivery proof, receipt record, supplier status), and what else?
- [Q22] *added* Would a Hindi supplier message be used? Can you read and correct the Hindi templates?

## Hypotheses these questions test (all Unverified lead)

Each is a guess from desk research. Do not repeat one to the interviewee as a fact.

| Id | Hypothesis | Tested by |
|---|---|---|
| H01 | Matching is largely solved for clean data; messy small-business books are where exact-match tools break | Q08, Q09, Q13 |
| H02 | Eligibility judgement (17(5), Rules 42 and 43, reverse charge) is outside matching and in no listed feature | Q11, Q13 |
| H03 | Templated chase reminders exist; whether they reduce late supplier filing is unknown | Q06, Q20 |
| H04 | Evidence for receipt and payment conditions is not part of any listed feature | Q12, Q21 |
| H05 | Vendor risk (cancelled supplier, habitual late filer) is thinly covered | Q06, Q07 |
| H06 | A practice-level gap exists for small businesses on Excel or Tally with a stretched accountant | Q04, Q08, Q15 |
| H07 | Invoice numbers written differently by supplier and buyer are a recurring cause | Q05 |
| H08 | One firm pulls 2B on the 14th, chases on the 15th, defers on the 18th | Q02, Q20 |
| H09 | Many CA firms do not chase suppliers because follow-up would be billed separately | Q20 |
| H10 | Notice defence is helped by recomputing across months; excess-ITC notices often come from an earlier month's invoice | Q12 |
| H11 | An early warning before the 14th, and e-invoice or e-way bill flags, are useful | Q19, Q20 |
| H12 | Some firms claim from the purchase register and adjust at the annual return (a risky practice, not a model) | Q01, Q16 |
| H13 | Price points conflict across commenters; no price can be set | Q13, Q15 |
| H14 | Model matching is untrustworthy at scale; simple rules are easier to debug | Q14 |

## The four CA items (Needs CA)

These are not hypotheses about practice but law the research could not settle. Each ships in the rule table as Needs CA with no value. A CA user records the source they checked; nothing else changes them.

| Item | Where asked |
|---|---|
| Section 16(4) deadline | Q16 |
| Current Section 17(5) list | Q17 |
| Rates after September 2025 | Q17 |
| ITC locking in GSTR-3B | Q16 |

## Note template (one page per interview)

```
Interview ____  Date ____  Role (CA / accounts head / owner) ____  Firm size ____
Consent given (yes/no) ____  Anonymised sharing (yes/no) ____
Number of clients or invoices per month ____  Books in ____  Return filed by ____

Per question (id, answer in their words, a number if they gave one, how sure they were):
Q__  ______________________________________________  number ____  sure / unsure
...
Surprises (things the document or this script got wrong):
______________________________________________________
Hypotheses moved (id, supported / contradicted / no evidence, and why):
______________________________________________________
Things they said they would never let software do:
______________________________________________________
Follow up with ____ about ____   Source they named for any legal point ____
```

Record legal points as their view with the source they named; do not copy them into the rule table. Only a CA user changes a rule.
