# GST ITC reconciliation

Checks a business's purchase bills against the government's GSTR-2B statement, shows how much input tax credit is safe to claim this month, and lists what to do about the rest.

> **Working prototype on synthetic data.** Not reviewed by a chartered accountant. Do not use it to prepare a real return. It never files or sends anything.

**Solution deck (problem, market, design, results):** [View the slides](https://docs.google.com/presentation/d/1hU68G6llzkI0WzWbfjAxqtfcghyAvJRqcCMxvSkKpls/edit?usp=sharing), dated 24 December 2026. Where the deck and this README differ, the README is current.

**Stakeholder overview (plain language, on Confluence):** [GST Input Tax Credit Reconciliation: Stakeholder Overview](https://baranamoy13.atlassian.net/wiki/spaces/PM/pages/229751/GST+Input+Tax+Credit+Reconciliation+Stakeholder+Overview). Access needs an account on that Atlassian site.

![The owner's home page: the amount safe to claim, what is left out and why, and a to-do list](docs/images/home.jpg)

## How a month works

![Upload, match, explain, decide, sign off](docs/images/flow.png)

![Fixed rules do matching and amounts, AI suggests, people decide](docs/images/who.png)

- **Matching and every amount** come from fixed rules.
- **The AI runs by itself** when bills are uploaded or corrected; nobody presses a button.
- **Suggestions** (why a bill differs, what type of purchase it is) come from small local models and are labelled as suggestions.
- **Outside AI services are optional**: reading bill photos, plain-language explanations, checking a notice reply. Without a key the app still works.
- **A person makes every decision**, and each one is recorded.

## What is in it

| Part | What it does |
|---|---|
| Home | Safe-to-claim figure and to-do list |
| Upload | Purchase list (Excel, CSV, Tally), GSTR-2B, single bills from PDF or photo |
| Bills that differ | Each difference with a likely reason, evidence and an action |
| Review pairs | Likely matches for a person to confirm, reject or undo |
| Supplier messages | Drafts to copy and send yourself, with an optional private reply link |
| Eligibility | Blocked-credit suggestions, with the law text where loaded |
| Notices | PDF upload (single or bulk), recalculation, draft reply, evidence pack |
| Also | Credit at risk, IMS decisions, payments (180-day rule), imports and reverse charge, sign-off, Excel export, rules, policy, team, settings, audit log |

## Screens

All show a fictional company.

| Upload | Bills that differ |
|---|---|
| ![Upload page](docs/images/upload.jpg) | ![Exceptions with likely reasons](docs/images/exceptions.jpg) |
| **Review pairs** | **Supplier messages** |
| ![Review pairs](docs/images/review.jpg) | ![Supplier messages](docs/images/messages.jpg) |
| **Eligibility** | **Notices** |
| ![Eligibility](docs/images/eligibility.jpg) | ![Notices](docs/images/notices.jpg) |

## The sample month

![Where the GST on purchases goes](docs/images/money.png)

![What matching found](docs/images/match.png)

## Tests on made-up data

Run on 28 December 2026. No real taxpayer data has been used, so real results are likely lower.

| Naming why a bill differs | Familiar cases (5,294) | Unfamiliar cases (56) |
|---|---|---|
| Local AI model, every case | 80.1% right | 28.6% right |
| Fixed rules alone | 52.0% right | 21.4% right |
| AI only when it is sure | 99.7% right, on 56% of cases | 94.7% right, on 34% of cases |

The "sure" row uses cut-offs fitted on made-up data, which an approver has not yet applied in the app. The rest of the cases go to a person. The deck shows slightly older figures.

## Built and not yet live

| | State |
|---|---|
| The app, run locally with Docker | Working |
| CI: backend tests, frontend build, smoke test, dependency audit, Terraform checks | Passing on GitHub |
| AWS deployment | Terraform written and checked offline; never applied |
| Release approval and branch rules | Not switched on |
| Observability (OpenTelemetry dashboards and alerts) | Not built. The deck's delivery slides describe the plan |
| Learning from reviewed answers | Planned |

## Run

Needs Docker only. Built with Next.js, FastAPI, Postgres and Qdrant.

Copy `.env.example` to `.env` and set `SECRET_KEY` (`openssl rand -hex 32`); the app will not start without it. Then:

```bash
docker compose up --build
```

Open http://localhost:3000 and create an account for a business. Use `docker-compose` (hyphen) if the `docker compose` plugin isn't installed.

- **Demo accounts:** with `SEED_DEMO=1`, executive, approver and ca accounts for Demo A and Demo B are created with the password in `DEMO_PASSWORD`. Never set this on a reachable server.
- **Messy test data:** [testdata/README.md](testdata/README.md) builds a sample company with planted errors.
- **Law text:** load section 17 of the CGST Act (a copy dated 1 January 2022) with `docker compose exec backend python -m app.law.load_act`.

## Test

```bash
docker compose run --rm -e SEED_DEMO=1 backend pytest -q
```

This starts the database if needed. Tests run on their own `gst_test` database and search collections, never the app's. CI (`.github/workflows/ci.yml`) runs the same command, plus a frontend build, a smoke test, a dependency audit and Terraform checks.

## Reset

This deletes all local data.

```bash
docker compose down -v
```

## Synthetic data

Each tenant's purchase register, GSTR-2B-style file and planted-cause truth file are generated from a seed. To write the files yourself:

```bash
docker compose run --rm -v "$PWD/world-out:/out" backend python -m app.world.generate --seed 1 --out /out
```

## Documentation

| Document | What it covers |
|---|---|
| [Solution deck (Google Slides)](https://docs.google.com/presentation/d/1hU68G6llzkI0WzWbfjAxqtfcghyAvJRqcCMxvSkKpls/edit?usp=sharing) | Problem, market, design, test results |
| [Stakeholder overview (Confluence)](https://baranamoy13.atlassian.net/wiki/spaces/PM/pages/229751/GST+Input+Tax+Credit+Reconciliation+Stakeholder+Overview) | Non-technical explanation of the product and its status |
| [Open items](backend/OPEN_ITEMS.md) | Every known limit, assumption and unbuilt piece |
| [Runbook](backend/RUNBOOK.md) | Deployment, backup, upgrade, rollback, monitoring, hardening |
| [Trust and safety note](backend/engagement/trust-note.md) | Boundaries and what data goes to which provider |
| [Specs](docs/specs/README.md) | The design of each piece |
| [Decisions](docs/adr) | Why it is built this way |
| [Product](PRODUCT.md) and [glossary](GLOSSARY.md) | Users, principles and terms |
| [AWS infrastructure](infra/README.md) | Terraform; written, not applied |

The tickets are in `.scratch/gst-itc-recon/issues/`. Dev-only credentials are in `docker-compose.yml`; `.env` is git-ignored.
