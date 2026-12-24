# 12: Tenant model settings

**What to build:** A tenant configures the strong, small and vision model slots: provider (Anthropic, OpenAI, OpenRouter or compatible), key, optional base URL, model. Keys are write-only.

**Blocked by:**

- 02 Roles, tenant isolation, audit log

**Status:** ready-for-agent

- [x] Keys are encrypted at rest and never returned by any endpoint or written to logs (test)
- [x] A base URL pointing at a private or link-local address is refused unless a development flag is set (test)
- [x] Saving runs a capability check (structured output for strong and small, image input for vision) and a failing slot cannot be enabled
- [x] Every result records which slot and model version produced it

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `slots/guard.py` (SSRF guard: https only, no embedded credentials, every resolved address must be public; `ALLOW_PRIVATE_BASE_URL=1` lifts it for development), `slots/llm.py` (Fernet encryption keyed from `SECRET_KEY`, one call path for Anthropic and OpenAI-style endpoints, capability checks, `complete()` for later tickets), `slots/api.py` (`GET/PUT /api/model-slots`, `POST .../enable|disable`, approver or CA only, audited without the key). Tables `model_slot` and `slot_call`; the database refuses an enabled slot whose check failed.
- Saving always switches the slot off; it must be turned on again after a passing check. A key is required again whenever the provider or address changes, so a saved key is never sent somewhere new. Redirects are not followed.
- Settings page: three slot forms (write-only key field).
- 21 new tests; 169 pass. The tests use a stand-in provider, so no real provider was called.

## Known limits

- Never run against a real Anthropic, OpenAI or compatible endpoint. Request shapes follow those providers' public formats from memory.
- Structured output is checked by asking for JSON and parsing it, not by each provider's strict schema mode.
- DNS is resolved once by the guard and again by the HTTP client, so a hostile DNS server could swap the answer in between.
- Rotating `SECRET_KEY` makes saved keys unreadable; slots would need their keys re-entered.
- Nothing yet routes work to these slots; later tickets call `llm.complete`.
