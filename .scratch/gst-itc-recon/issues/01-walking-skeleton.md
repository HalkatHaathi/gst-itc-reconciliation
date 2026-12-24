# 01: Walking skeleton

**What to build:** One command starts the whole stack and a seeded month appears on a month board, read from the database. Tests run in CI.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [x] One compose command starts (run with the standalone `docker-compose` 5.8.1 binary) the database, backend and frontend
- [x] The month board shows a seeded record read from the database
- [x] One test command runs and passes (2 tests, run against a throwaway Postgres container)
- [ ] The same test command runs in CI (workflow written, not yet run on GitHub)
- [ ] Run steps are written down (README) and work on a clean checkout (not yet tried)

**Spec:** see docs/specs/README.md for the piece this belongs to.
