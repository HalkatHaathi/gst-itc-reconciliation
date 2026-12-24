# GST ITC reconciliation

An AI-engineering and FDE showcase on synthetic data. Specs: `docs/specs/README.md`. Tickets: `.scratch/gst-itc-recon/issues/`. Nothing here files anything.

## Run

Full deployment, backup, upgrade, rollback and monitoring steps: [backend/RUNBOOK.md](backend/RUNBOOK.md).

Needs Docker only.

First put your own `SECRET_KEY` in `.env` (see `.env.example`); the app will not start without one.

```bash
docker compose up --build
```

Open http://localhost:3000 and create an account for a business. With `SEED_DEMO=1`, dev-only seeded accounts (executive, approver and ca, for tenants Demo A and Demo B) are created with the password in `DEMO_PASSWORD`. Use `docker-compose` (hyphen) if the `docker compose` plugin isn't installed.

## Test

```bash
docker compose run --rm -e SEED_DEMO=1 backend pytest -q
```

This starts the database if needed. Tests run on their own `gst_test` database and search collections, never the app's. CI runs the same command (`.github/workflows/ci.yml`).

## Reset

```bash
docker compose down -v
```

Dev-only credentials are in `docker-compose.yml`; there are no real secrets in this repo (`.env` files are git-ignored).

## Synthetic data

Each tenant's purchase register, GSTR-2B-style file and planted-cause truth file are generated from a seed and loaded on startup. To write the files yourself:

```bash
docker compose run --rm -v "$PWD/world-out:/out" backend python -m app.world.generate --seed 1 --out /out
```

## Open items

Every known limit, assumption, unrun check and unbuilt piece is listed in [backend/OPEN_ITEMS.md](backend/OPEN_ITEMS.md). `backend/tests/test_open_items.py` checks the register and probes the limits it can, so a resolved item shows up as a failing test.
