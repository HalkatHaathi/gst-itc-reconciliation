# 16: Law corpus and hybrid retrieval

**What to build:** Official documents are snapshotted with source URL, fetch date and effective window, chunked, embedded with bge-m3 and searched with dense plus sparse ranking in Qdrant. A citation that does not resolve is blocked.

**Blocked by:**

- 01 Walking skeleton

**Status:** ready-for-agent

- [x] Qdrant runs on loopback with a key and is part of the compose stack
- [x] Effective windows filter before ranking
- [x] Retrieval recall at 5 and 10 is reported on a hand-written set of English and Hindi-English questions including exact section numbers, comparing hybrid, dense-only and sparse-only
- [x] Every citation must resolve to a stored chunk (hard fail)
- [x] Fetching respects site terms and runs at low frequency

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `law/` package: `chunk.py` (keeps the section a chunk sits under), `embed.py` (bge-m3 behind `EMBEDDER=bge-m3`; default is an offline hashing stand-in), `qdrant.py` (REST client, dense + sparse named vectors, reciprocal rank fusion), `store.py` (ingest, search, citation check), `fetch.py` (polite fetcher), `fixture.py` + `evalset.py` (made-up statute and 24 questions), `api.py` (`/api/law/search`, `/check-citations`, `/fetch` (CA only, audited), `/documents`, `/eval`).
- Qdrant is a compose service with a required API key (`QDRANT_API_KEY`, dev default) published on `127.0.0.1:6340` (6333 was taken by another container on this machine). Without the key it answers 401.
- Effective window is a payload filter applied inside the vector query, so it runs before ranking. Fixture documents are flagged and never appear in ordinary searches.
- A citation is `{chunk_id, optional quote}`. No such chunk, or a quote that is not in the chunk, is a hard failure (`UnresolvedCitation`, 422 on the endpoint). A chunk outside its window on the as-of date is reported as stale.
- Fetching: official hosts only (`cbic-gst.gov.in`, `gst.gov.in`, `indiacode.nic.in`), https only, SSRF guard, redirects followed by hand and re-checked, robots.txt read first and obeyed, 60 s minimum between contacts to a host, a 2 s pause, a 7-day cache, HTML or plain text up to 2 MB.
- Recall on the fixture (stand-in embedder, 24 questions: 8 English, 8 Hindi-English, 8 exact section numbers): at 5 and 10 all three modes score about 1.0; at 1, hybrid 1.0, dense 0.875 (section numbers 0.625), sparse 0.875 (English 0.625). 242 tests pass.

## Known limits

- **bge-m3 was not run.** It is not installed (it needs the FlagEmbedding package, torch and about 2 GB of model files). The recall numbers are from the hashing stand-in and are labelled so; rerun `POST /api/law/eval` with `EMBEDDER=bge-m3` once installed. Installing it needs your OK.
- The corpus is a made-up statute of 31 sections, so recall at 5 and 10 saturates and the Hindi-English questions share their key nouns with the text. These numbers prove the machinery, not retrieval quality on real law.
- **No real law has been fetched.** The fetcher is tested only against a mock server. The robots and terms of the three official sites have not been read; do that before the first live fetch. PDFs are not supported yet (most circulars are PDFs).
- Allowlist is a constant in code, not tenant-editable. The 60 s interval is checked per database, not per process.
- Collections are named by embedder, so switching embedders needs a re-index; there is no migration command.
