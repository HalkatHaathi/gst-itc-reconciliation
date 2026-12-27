# Deployment runbook

Status: written and checked against the code; the clean-machine timing is recorded at the end. This stack is a project on synthetic data. **It is not production-hardened** (see "Before real data"). Nothing in it files a return or sends a message.

## 1. What runs

| Service | Image | Port (this machine only) | Holds |
|---|---|---|---|
| db | postgres:16 | none published | all records, audit log, call logs |
| qdrant | qdrant/qdrant:v1.12.4 | 127.0.0.1:6340 | the law corpus index (rebuildable) |
| backend | built from `backend/` | 127.0.0.1:8000 | API and the tests |
| frontend | built from `frontend/` | 127.0.0.1:3000 | the web app |

Needs Docker (with Compose) and about 4 GB of free disk. Use `docker-compose` (hyphen) where the `docker compose` plugin is missing.

## 2. First run (target: under 30 minutes, most of it the first image build)

```bash
git clone <this repository> gst-recon && cd gst-recon
cp .env.example .env
sed -i.bak "s/^SECRET_KEY=$/SECRET_KEY=$(openssl rand -hex 32)/" .env && rm .env.bak
docker compose up --build -d
docker compose ps
```

Wait until `backend` answers (about a minute after the build; the database is seeded on start):

```bash
curl -s http://127.0.0.1:8000/health
```

Open http://localhost:3000 and press "Create an account for your business". Staff accounts are still added from the command line: `docker compose run --rm backend python -m app.admin "Company name" you@example.com approver` (or `owner`, `executive`, `ca`; the password is prompted). Demo companies and logins exist only when `SEED_DEMO=1` is set (the tests set it). Then run the tests as a final check (they use their own `gst_test` database and search collections):

```bash
docker compose run --rm -e SEED_DEMO=1 backend pytest -q
```

## 3. Environment variables

Set in `.env` (git-ignored, mode 600). Compose reads it.

| Variable | Used by | Default | Notes |
|---|---|---|---|
| `SECRET_KEY` | backend | none, required | Signs logins and encrypts tenants' model API keys at rest. At least 32 random characters (`openssl rand -hex 32`); the backend refuses to start otherwise. Changing it signs everyone out and makes stored tenant keys unreadable; they must be pasted again. |
| `QDRANT_API_KEY` | backend, qdrant | `dev-only-qdrant-key` | Key the vector store requires. Set your own if the port is ever exposed. |
| `QDRANT_URL` | backend | `http://qdrant:6333` | Set by compose. |
| `DATABASE_URL` | backend | set by compose | Postgres connection string. |
| `BACKEND_URL` | frontend | `http://backend:8000` | Set by compose. |
| `APP_AI_KEY` | backend | unset | The app owner's AI key, used for every company that has not set up its own. Unset means no AI: photo and PDF bills cannot be read, everything else works. |
| `APP_AI_MODEL` | backend | unset | Model for reading bills, columns and drafts. Needed together with `APP_AI_KEY`; must accept pictures. |
| `APP_AI_MODEL_STRONG` | backend | unset | Model for second opinions. Unset leaves that slot off. |
| `APP_AI_BASE_URL` | backend | Google Gemini | Any OpenAI-compatible address. |
| `APP_AI_DAILY_CALLS` | backend | 50 | Most calls one company may make in a day on the shared key. A company cannot raise it. |
| `APP_AI_DAILY_CALLS_TOTAL` | backend | 500 | Most calls all companies together may make in a day on the shared key. Failed calls count too. |
| `DEMO_PASSWORD` | backend | unset | Password for the demo logins. Required with `SEED_DEMO=1`; the tests make their own. |
| `SEED_DEMO` | backend | unset | Set to `1` to load the demo companies and logins (tests and demos only). **Leave unset on a server other people can reach.** |
| `EMBEDDER` | backend | `hashing` | How law and policy text is searched. `hashing` is the offline stand-in: words only, nothing leaves the server. `bge-m3-openrouter` also matches by meaning; law text, every company's policy text and the searches go to OpenRouter. `bge-m3` runs locally but is not installed. **After switching, a CA must run `POST /api/law/reindex` once**: until then searches find nothing. |
| `EMBEDDER_KEY` | backend | unset | OpenRouter key for `bge-m3-openrouter`. Set a credit limit on it at OpenRouter; the app has no cap of its own on these calls. |
| `LAW_COLLECTION_PREFIX` | backend | built in | Vector collection name prefix (tests use their own). |
| `ALLOW_PRIVATE_BASE_URL` | backend | unset | Tests only: lets a tenant model base URL point at a private address. **Leave unset anywhere else.** |

## 4. Secrets handling

- Keys live in `.env` or the host's secret store, never in the repository (`.env` and `.env.*` are ignored; `.env.example` holds names only).
- A tenant's own model key is pasted in the model settings screen, stored encrypted with `SECRET_KEY`, never shown again, and scrubbed from every logged error.
- The dev accounts and the dev database password are for this machine only. Before real data: new database password in `docker-compose.yml`, remove the seeded accounts, and put the services behind your own TLS and sign-in.
- If a key was ever pasted anywhere it should not have been, rotate it at the provider.

## 5. Backups

Records are in Postgres; the vector index can be rebuilt from them.

```bash
mkdir -p backups && docker compose exec -T db pg_dump -U gst -Fc gst > backups/gst-$(date +%Y%m%d-%H%M).dump
```

Restore into an empty database (this replaces what is there):

```bash
docker compose exec -T db dropdb -U gst --if-exists gst && docker compose exec -T db createdb -U gst gst
docker compose exec -T db pg_restore -U gst -d gst < backups/<file>.dump
```

Rebuild the law index after a restore (CA only, via the app's reindex action, `POST /api/law/reindex`). Keep dumps off this machine; they hold company data and encrypted keys. A restore was exercised by the test in `tests/test_ops.py` only as far as the dump command; a full restore drill on your data is yours to do and record.

## 6. Upgrade and rollback

Upgrade:
1. Back up (section 5).
2. `git pull`, then `docker compose up --build -d`.
3. The schema is applied on start with `create ... if not exists` and `add column if not exists`: additive only, no destructive migrations.
4. Run `docker compose run --rm -e SEED_DEMO=1 backend pytest -q`, then open the app.

Rollback:
1. `git checkout <previous tag or commit>` and `docker compose up --build -d`. Because upgrades only add tables and columns, older code runs against the newer schema.
2. If data was damaged, restore the backup from step 1 of the upgrade (section 5).
3. Reset to a blank demo with `docker compose down -v` (this deletes all data).

## 7. Monitoring

An Approver or CA calls `GET /api/ops/status` (or checks it daily). It returns the numbers below and a plain list of alerts.

| Watch | Where it shows | Alert default (a place to look, not tuned) |
|---|---|---|
| Cost caps | `limits`, `slot_calls_today` | Warn at 80% of a daily limit; at the limit tenant model slots refuse new calls |
| Model errors | `slots_24h` | More than 20% failing over at least 10 calls in 24 hours |
| Queue sizes | `queues` (intake rows to review, match proposals pending, chase messages awaiting approval, notice replies not ready, notices due within 3 days) | 100 or more in a queue; any notice due within 3 days |
| Calibration drift | `calibration` | Cut-offs still provisional, fitted for a different model version than the one now called, or older than 30 days: run calibration again |
| Rules awaiting a CA | `rules_not_verified` | Informational |

Set the daily limits (Approver or CA): `PUT /api/ops/caps` with `daily_slot_calls` (null for none). Days are UTC. The tenant slots have a call limit, not a money limit, because their prices are the tenant's.

Also look at: `docker compose ps`, `docker compose logs backend --tail 200`, disk use of the `dbdata` and `qdrantdata` volumes.

## 8. Turning models off

- A tenant's models: disable a slot in the model settings screen. Every feature that uses a model has a plain fallback and says so.

## 9. Before real data

AWS deployment with TLS, private networking, rate limiting on sign-in and managed backups is described in [infra/README.md](../infra/README.md); it has not been applied yet.

Not done in this project: TLS, real authentication, per-user password policy, rate limiting, log shipping, off-site backups, patching and image scanning, a data-processing agreement with every model provider, and a CA's review of the eligibility rules. Real taxpayer data must not be loaded until these are handled.
