"""Loads section 17 of the CGST Act from CBIC's consolidated PDF: `python -m app.law.load_act`. Run it again after the data is reset.

Only section 17 is taken: the newest copy that allows automated requests is dated 1 January 2022, and other sections have changed since.
"""
import io
import re
import time
from datetime import date
from urllib.robotparser import RobotFileParser

import httpx
from pypdf import PdfReader

from ..db import connect
from . import fetch, store

HOST = "cbic-gst.gov.in"
URL = f"https://{HOST}/pdf/CGST-Act-2017-amended-01012022.pdf"
TITLE = "CGST Act 2017, section 17 (CBIC copy as on 1 January 2022, later amendments not included)"


def section_17(pages: list[str]) -> str:
    """The section's own words: page headings and footnotes (which quote repealed wording) are left out."""
    body = []
    for page in pages:
        page = re.split(r"(?m)^[ \t]{40,}$", page)[0]  # the rule above the footnotes is a long blank line
        body.append(re.sub(r"(?m)^\s*(CHAPTER V INPUT TAX CREDIT|\d{1,3})\s*$\n?", "", page))
    text = "\n".join(body)
    start = text.rindex("17. Apportionment of credit and blocked credits")
    text = text[start:text.index("18. Availability of credit in special circumstances", start)]
    lines = " ".join(text.split())
    return "Section 17\n\n" + lines.replace(" (5) Notwithstanding", "\n\n(5) Notwithstanding")


def main() -> None:
    with connect() as conn, httpx.Client(follow_redirects=False, timeout=60) as client:
        rp = RobotFileParser()
        rp.parse(fetch._get(client, f"https://{HOST}/robots.txt", conn, HOST).text.splitlines())
        if not rp.can_fetch(fetch.USER_AGENT, URL):
            raise SystemExit("The site does not allow fetching this address")
        time.sleep(fetch.PAUSE_SECONDS)
        r = fetch._get(client, URL, conn, HOST)
        if r.status_code != 200 or not r.content.startswith(b"%PDF-") or len(r.content) > 5_000_000:
            raise SystemExit(f"Not the expected PDF (status {r.status_code})")
        text = section_17([p.extract_text() or "" for p in PdfReader(io.BytesIO(r.content)).pages])
        print(store.ingest(conn, url=URL, kind="act", title=TITLE, text=text, effective_from=date(2022, 1, 1), effective_to=None), len(text), "characters")


if __name__ == "__main__":
    main()
