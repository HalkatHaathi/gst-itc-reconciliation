# Trust and safety note

Review status: Not reviewed. A CA is asked to review this note and the eligibility parts before it is shared outside the project. This project runs on synthetic data only.

## The boundaries
1. **The system recommends and prepares. A person approves.** Matching, causes, eligibility flags, chase messages and notice replies are proposals. Each needs a named person's decision, recorded with their role.
2. **Nothing is filed and nothing is sent.** There is no route that files a return, replies to a notice, or sends a message to a supplier. Chase messages and reply drafts are text a person copies out. A test scans the routes for any such path.
3. **Law is a dated rule, not a guess.** Values the research could not settle ship as Needs CA with no value, and the code does not hard-code them (a test scans for it). Only a CA user records a rule value, with the source they checked.
4. **Every number in a draft traces to a calculation, and every legal citation resolves to a stored source,** or the draft cannot be marked ready.
5. **Every action is in the audit log** (who, role, what, before and after).

## What data goes to which provider
Everything below happens only for a company that has turned the feature on, except document search, which the app's owner sets for everyone. The system's own database, vector index and files stay on the machine it runs on.

| Feature | Who sees it | What they see | Turn it off |
|---|---|---|---|
| Strong model: second opinion, plain-words narration, law-change proposals, LLM-only baseline | The company's own chosen provider (Anthropic, OpenAI, OpenRouter or compatible) | The same evidence text; for law-change proposals the changed text of an official page | Disable the strong slot in model settings |
| Small model: chase message tone, column-header mapping, narration | The company's own chosen provider | Chase message text, which includes the supplier's name, invoice numbers and tax amounts the company already shares with that supplier. For column mapping, headers only; no row values. | Disable the small slot |
| Vision model: reading photographs of bills | The company's own chosen provider | The whole picture of the bill, which holds names, GSTINs and amounts | Disable the vision slot; photos then cannot be read and nothing is guessed |
| Embeddings for searching law and company policy documents | By default nobody: computed locally. If the app's owner sets `EMBEDDER=bge-m3-openrouter`, OpenRouter and the provider it picks; each request accepts only providers that keep no data | Law text, every company's uploaded policy documents, and search words. When a model checks a notice reply, also the first 2,000 characters of the draft, which can hold the company's figures | The app's owner sets `EMBEDDER=hashing`; this is one setting for the whole app, not per company |
| Fetching official law pages | The official site | Only the page address, from an allowlist of official hosts | Do not use the fetch action |

A company's own model key is pasted once in settings, stored encrypted, never shown again, and scrubbed from logged errors.

Photographs stay in the company's own rows, are served only to that company, and are never sent to any other provider than the one the company chose for vision.

## How to turn each model off
- Each of strong, small and vision: disable the slot in model settings. Features that need it say so and fall back to plain rules or to a person.
- Daily limits on model use: `PUT /api/ops/caps`.

## What this project does not claim
- Every accuracy figure is on synthetic data. The results page separates measured figures from ones that depend on simulated inputs, and says where nothing works yet.
- No real taxpayer data may be loaded until the hardening list in `backend/RUNBOOK.md` (section 9) is done and a CA has reviewed the eligibility rules.
- Nothing here is legal advice.
