"""Fetching official documents politely: allowlisted domains only, https, robots.txt respected, one request burst per host per interval,
cached copies reused, size and type limits. Run on demand by a CA, never in a loop."""
import time
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from ..slots import guard
from . import store

ALLOWLIST = ("cbic-gst.gov.in", "gst.gov.in", "indiacode.nic.in")
USER_AGENT = "gst-itc-recon-research/0.1 (low-frequency fetcher; honours robots.txt)"
MIN_INTERVAL_SECONDS = 60
CACHE_DAYS = 7
MAX_BYTES = 2_000_000
PAUSE_SECONDS = 2.0
MAX_REDIRECTS = 3
TRANSPORT = None  # tests put an httpx.MockTransport here


class Refused(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _check(url: str) -> None:
    try:
        guard.check_url(url)
    except guard.Refused as e:
        raise Refused(str(e)) from e


def official(host: str) -> bool:
    return any(host == d or host.endswith("." + d) for d in ALLOWLIST)


class _Text(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section", "article"}

    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in self.BLOCK:
            self.out.append("\n\n" if tag != "br" else "\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def to_text(body: str, content_type: str) -> str:
    if "html" not in content_type:
        return body.strip()
    p = _Text()
    p.feed(body)
    return "\n".join(line.strip() for line in "".join(p.out).splitlines()).strip()


def _get(client: httpx.Client, url: str, conn, host: str):
    """One GET that stays on allowlisted https hosts, follows a few redirects by hand and is logged for the interval rule."""
    for _ in range(MAX_REDIRECTS + 1):
        u = urlsplit(url)
        if u.scheme != "https" or not official(u.hostname or ""):
            raise Refused(f"Redirected away from an official https address ({u.hostname})")
        _check(url)
        conn.execute("insert into fetch_log (host, at) values (%s, now())", (u.hostname,))
        r = client.get(url, headers={"user-agent": USER_AGENT})
        if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
            url = urljoin(url, r.headers["location"])
            continue
        return r
    raise Refused("Too many redirects")


def fetch(conn, url: str, kind: str, effective_from: date, effective_to: date | None = None, title: str | None = None, force: bool = False) -> dict:
    u = urlsplit(url)
    host = u.hostname or ""
    if u.scheme != "https":
        raise Refused("Only https addresses are fetched")
    if not official(host):
        raise Refused(f"{host} is not on the official-source list ({', '.join(ALLOWLIST)})")
    _check(url)
    if not force:
        row = conn.execute("select id from source_doc where url = %s and fetched_at > %s order by id desc limit 1", (url, datetime.now(timezone.utc) - timedelta(days=CACHE_DAYS))).fetchone()
        if row:
            return {"doc_id": row["id"], "cached": True, "chunks": 0}
    last = conn.execute("select max(at) as at from fetch_log where host = %s", (host,)).fetchone()["at"]
    if last and (datetime.now(timezone.utc) - last).total_seconds() < MIN_INTERVAL_SECONDS:
        raise Refused(f"{host} was contacted less than {MIN_INTERVAL_SECONDS} seconds ago; try again later", 429)
    with httpx.Client(transport=TRANSPORT, follow_redirects=False, timeout=30) as client:
        robots = _get(client, f"https://{host}/robots.txt", conn, host)
        if robots.status_code >= 500:
            raise Refused(f"{host} robots.txt could not be read ({robots.status_code}); not fetching")
        rp = RobotFileParser()
        rp.parse(robots.text.splitlines() if robots.status_code == 200 else [])
        if not rp.can_fetch(USER_AGENT, url):
            raise Refused(f"{host} robots.txt does not allow fetching this address")
        time.sleep(PAUSE_SECONDS)
        r = _get(client, url, conn, host)
    if r.status_code != 200:
        raise Refused(f"The site answered {r.status_code}")
    ctype = r.headers.get("content-type", "").split(";")[0].strip().lower()
    if ctype not in ("text/html", "text/plain"):
        raise Refused(f"Content type {ctype or 'unknown'} is not supported yet (HTML and plain text only)")
    if len(r.content) > MAX_BYTES:
        raise Refused("The document is larger than the size limit")
    text = to_text(r.text, ctype)
    if not text:
        raise Refused("The document has no readable text")
    out = store.ingest(conn, url=url, kind=kind, title=title or url, text=text, effective_from=effective_from, effective_to=effective_to)
    return {**out, "cached": False}
