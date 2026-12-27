# GST ITC reconciliation

Checks a business's purchase bills against the government's GSTR-2B statement, shows how much input tax credit is safe to claim this month, and lists what to do about the rest.

> **Working prototype on synthetic data.** Not reviewed by a chartered accountant. Do not use it to prepare a real return. It never files or sends anything.

**Stakeholder overview (plain language, on Confluence):** [GST Input Tax Credit Reconciliation: Stakeholder Overview](https://baranamoy13.atlassian.net/wiki/spaces/PM/pages/229751/GST+Input+Tax+Credit+Reconciliation+Stakeholder+Overview). Access needs an account on that Atlassian site.

![The owner's home page: the amount safe to claim, what is left out and why, and a to-do list](docs/images/home.jpg)

## How a month works

![Upload, match, explain, decide, sign off](docs/images/flow.png)

![Fixed rules do matching and amounts, AI suggests, people decide](docs/images/who.png)

- **Matching and every amount** come from fixed rules.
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

This starts the database if needed. Tests run on their own `gst_test` database and search collections, never the app's. CI (`.github/workflows/ci.yml`) is set up to run the same command, plus a frontend build and a smoke test; it has not run on GitHub yet ([OI-015](backend/OPEN_ITEMS.md)).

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
| [Stakeholder overview (Confluence)](https://baranamoy13.atlassian.net/wiki/spaces/PM/pages/229751/GST+Input+Tax+Credit+Reconciliation+Stakeholder+Overview) | Non-technical explanation of the product and its status |
| [Open items](backend/OPEN_ITEMS.md) | Every known limit, assumption and unbuilt piece |
| [Runbook](backend/RUNBOOK.md) | Deployment, backup, upgrade, rollback, monitoring, hardening |
| [Trust and safety note](backend/engagement/trust-note.md) | Boundaries and what data goes to which provider |
| [Specs](docs/specs/README.md) | The design of each piece |
| [Decisions](docs/adr) | Why it is built this way |
| [Product](PRODUCT.md) and [glossary](GLOSSARY.md) | Users, principles and terms |
| [AWS infrastructure](infra/README.md) | Terraform; written, not applied |

The tickets are in `.scratch/gst-itc-recon/issues/`. Dev-only credentials are in `docker-compose.yml`; `.env` is git-ignored.
