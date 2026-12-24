# Product

<!-- impeccable:product-schema 1 -->

Inferred from the repository and the project owner's brief; no interview round was held (disclosed to the owner in the redesign turn). Correct anything wrong.

## Platform

web

## Stack
Existing: Next.js 15 (App Router, server components and server actions) with Tailwind 4, a FastAPI backend. System fonts only (the container build has no font download).

## Users
An Owner of a small Indian business with no CA or accountant, who does every step alone, often on a phone, and wants one figure and a short to-do list. In a business with staff, three more roles: an Accounts executive (loads books, runs matching, works exceptions), an Approver (signs decisions, sets limits), a CA (verifies law values for their company, reviews notice replies). The Owner adds and removes people. One person may work for several GST numbers. Outside the company: a CA with several clients, an Auditor who only looks, a supplier who answers a chase through a private link, and a lender who receives a one-page PDF from the owner. The three staff roles work at a desk, in long sessions, around the monthly return deadline, with tables of invoices open most of the day.

## Product Purpose
GST input tax credit reconciliation: match the purchase books with the portal's statement, explain why each exception differs, flag blocked or at-risk credit, prepare supplier chase drafts and notice replies. It recommends and prepares; a person decides; nothing is filed or sent. Success is that an executive can see what needs a decision, why, and with what evidence, and a reviewer can sign it.

## Positioning
An AI-engineering showcase and problem-to-solution pipeline on synthetic data, not a market product. Honesty about state is the point: every figure is labelled synthetic, simulated, unverified or needs-CA.

## Operating Context
Dense tables of invoices, amounts in rupees, GSTINs and invoice numbers shown raw. Verification states (Verified, Unverified lead, Stale, Conflicting, Could not check, Needs CA) appear throughout. Dates and months matter (returns, the 20th, carry-forward).

## Capabilities and Constraints
Month board; team, several GST numbers, a second person for sign-off; settling and carrying bills, assigning with a due date and comments; Excel download with GSTR-3B figures; Tally files; a CA's client list and applying a checked rule to chosen clients; supplier reply links; Auditor role and a year file; ASMT-10 and DRC-01 notices; a one-page PDF for a lender; exceptions; review queue; explanations with a second opinion; credit at risk; chase list; eligibility (blocked credit, part D); IMS decisions; payments; imports and reverse charge; file and photo intake; rules and policy; notices with recompute, reply drafts and evidence pack; scorecard and results; settings; audit log. Synthetic data only. No real taxpayer data.

## Brand Commitments
Name: GST ITC reconciliation. No logo exists. The wording "Synthetic", "Nothing is filed" and the verification-state names (now including "Standard rule") are binding and must stay visible.

## Product Principles
1. Show state before decoration: every claim carries its status.
2. People decide, the tool prepares: decision controls are obvious and attributed.
3. Numbers are the content: tabular, aligned, never hidden behind cards.
4. Familiar ERP patterns over invention.

## Accessibility & Inclusion
Keyboard operable, visible focus, contrast at least 4.5:1, status never by colour alone.
