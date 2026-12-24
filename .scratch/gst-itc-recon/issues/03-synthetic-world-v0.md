# 03: Synthetic world v0

**What to build:** One fictional tenant-month (about 800 purchase invoices) with three planted causes (late supplier filing, invoice-number format, value difference), a purchase register, a GSTR-2B file in the public JSON structure, and a truth file, loaded into the app.

**Blocked by:**

- 01 Walking skeleton

**Status:** ready-for-agent

- [x] Every generated GSTIN passes its checksum (the checksum code also accepts a known-good public example and rejects a typo)
- [x] The same seed produces byte-identical output (register, 2B file and truth file compared byte for byte; another seed differs)
- [x] The truth file lists the planted cause and correct action for each record
- [x] A test proves pipeline code never reads the truth file; only the scorer does (source scan: only the generator, loader, scorer and the schema file may mention it)
- [x] Messy invoice numbers cover the Reddit-style variants (seven kinds: leading zeros, separators, FY compact/drop/order, a hard prefix swap, case)

**Spec:** see docs/specs/README.md for the piece this belongs to.

**Built (notes):** counts 812 invoices, 32 late-filing, 41 number-format, 24 value-difference (97 planted, the rest clean); a second tenant has 640. Generator: `backend/app/world/generate.py` (also a command line: seed, size, output folder). Written as files, then read back and loaded the way a client export would be.

**Known limits:**
- The GSTR-2B key names (ctin, trdnm, supfildt, inum, itcavl and so on) are from memory of the public structure and could not be confirmed by search; check against a downloaded 2B file before ticket 4 relies on them.
- GSTINs have valid checksums but random PANs; they are fictitious and could in theory coincide with a real number.
- Names and narrations come from word lists; model-generated surface detail is ticket 10. Late-filing invoices are simply absent from this month's 2B (no next-month file yet). Tax rates are arbitrary test values.
- Tests changed the shared dev database state; `docker-compose down -v` resets it.
