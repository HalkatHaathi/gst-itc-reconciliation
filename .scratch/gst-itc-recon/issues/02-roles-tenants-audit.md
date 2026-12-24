# 02: Roles, tenant isolation, audit log

**What to build:** Three roles (Accounts executive, Approver, CA) sign in. A tenant sees only its own data. Every state change is recorded in an append-only audit log that people can filter.

**Blocked by:**

- 01 Walking skeleton

**Status:** ready-for-agent

- [x] Each endpoint rejects the wrong role and the wrong tenant (automated test: every route refuses a request with no token; wrong role gets 403; another tenant's month gets 404)
- [x] Every state change writes an audit event with who, role, when, before and after
- [x] The audit log cannot be switched off (database triggers refuse update, delete and truncate) and can be filtered by actor, object and date. Limit: the app connects as the table owner, so a privileged person could still drop the triggers; a separate app role is the upgrade before any real deployment
- [x] Tenant id is applied to every query

**Spec:** see docs/specs/README.md for the piece this belongs to.
