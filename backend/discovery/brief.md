# Discovery brief

Review status: Not reviewed. This brief and the [interview script](interview-script.md) are drafts for the project owner. Before either is shared outside the project, a CA or accounts practitioner is asked to review the eligibility and legal parts. Reviewed by: (name) ____  Date: ____  Source of their authority: ____

Everything here comes from a desk research document and five Reddit threads. The document says plainly that this is a stand-in for interviews and a weak one. Statements taken from anecdotes are an **Unverified lead**. The four items a CA must settle are **Needs CA**. No figure here is a measured result.

## The problem
A business can claim input tax credit on a purchase only if the supplier reported the invoice, the goods arrived, the tax reached the government, and the claim is made in time. Since January 2022 the monthly statement GSTR-2B decides what can be claimed and is built from what suppliers file, not from the buyer's books. Each month someone compares the books to it within about six days, chases suppliers whose invoices are missing, and decides invoice by invoice what is claimable. When this goes wrong, credit is delayed, lost after the deadline, or claimed wrongly and challenged later.

What the evidence supports: mismatches are a leading trigger of GST notices, and reconciling is slow enough that small clients get skipped. What it does not support: a national rupee figure for credit lost, a typical mismatch rate, or how much time a tool saves. Measuring those for one partner is the Week 1 and 2 baseline.

## The people (a reading of five threads, not a finding)
| Who | What they do | What they want |
|---|---|---|
| CA firm | Reconcile for many clients, file the return, answer notices | Less manual tick-through; defensible notice replies. Some leave supplier chasing to the client. |
| SME accounts team | Keep the books (Tally, Excel, photos of bills), chase suppliers | An early chase list and fewer surprises |
| Approver | Decides what the business claims | Reasons beside each recommendation; nothing filed without them |

## The monthly cycle (days 1 to 20 for a monthly filer)
| Day | What happens | Who |
|---|---|---|
| 1 to 10 | Suppliers prepare and file GSTR-1 (due the 11th) or use the Invoice Furnishing Facility | Supplier |
| About 8 to 9 | An early chase list could exist if supplier filings can be seen legitimately (not confirmed; simulated here) | Accounts team |
| 11 | GSTR-1 due | Supplier |
| 14 | GSTR-2B is generated; records not acted on in IMS count as accepted | Portal |
| 14 to 20 | Download 2B and IMS, match, chase suppliers (one firm: follow up on the 15th, defer unresolved on the 18th), decide claims, compute and file GSTR-3B (due about the 20th) | Accounts team, CA, approver |
| After 20 | Notices can arrive; DRC-01C allows seven days (Needs CA to confirm) | CA |

## What is measured
Baseline for any real partner (none of these is claimed for this project): hours per cycle; share of invoices unmatched and how many are resolved before the 20th; credit delayed or lost in rupees; how often a reviewer overrides the tool; time to answer a notice. This project reports only simulated equivalents, labelled so.

## The shape the project took
Matching alone is crowded. The project does not try to win there. It keeps matching as rules and spends the effort where the document says tools are thin: explaining why an invoice or period does not reconcile (including across months), the eligibility checks, an early supplier alert with a chase list, and notice support with evidence. The tool recommends and prepares, a person approves, and nothing is filed or sent.

Risk to the idea: the 57th GST Council meeting on 8 October 2026 recommended, from the April 2027 return period, mechanisms to correct differences between returns. These are recommendations, not law yet. Portal automation may shrink the matching problem. **Unverified lead.**

## Hypotheses (all Unverified lead)
The fourteen hypotheses H01 to H14 and the questions that test each are in the [interview script](interview-script.md).

## The four items that need a CA (Needs CA)
Section 16(4) deadline; the current Section 17(5) list; rates after September 2025; ITC locking in GSTR-3B. They ship in the rule table with no value until a CA records the source they checked.

## First two weeks with a real partner (plan, not done)
1. Days 1 to 2: shadow the monthly cycle; read the consent line; interview using the script.
2. Days 3 to 5: collect one month of real exports under a written agreement; map columns; load into a separate tenant.
3. Days 6 to 8: measure the manual baseline (hours, share unmatched, resolved before the 20th).
4. Days 9 to 12: run the pipeline in parallel without acting; compare with the CA's final decisions.
5. Days 13 to 14: agree what to change and the next month.

## Review request (to send to a CA or accounts practitioner)
"I am building a practice project on GST credit reconciliation and wrote a short brief and an interview script. Could you read them and mark anything that is wrong, outdated or missing, especially the legal points and the four items listed as Needs CA? I will not share them outside the project until you have. A short reply is enough; please tell me which source you checked for any legal point."
