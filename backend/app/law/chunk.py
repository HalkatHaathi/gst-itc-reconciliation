"""Splits a document into chunks that each keep the section or rule they sit under."""
import re

MAX_CHARS = 900
HEADING = re.compile(r"^\s*(?:Section|Rule)\s+(\d+[A-Za-z]*(?:\s*\(\s*[A-Za-z0-9]+\s*\))*)", re.I)


def _split_long(text: str) -> list[str]:
    if len(text) <= MAX_CHARS:
        return [text]
    out, cur = [], ""
    for sentence in re.split(r"(?<=[.;])\s+", text):
        while len(sentence) > MAX_CHARS:  # a sentence with no stop: cut it
            out.append(sentence[:MAX_CHARS])
            sentence = sentence[MAX_CHARS:]
        if cur and len(cur) + len(sentence) + 1 > MAX_CHARS:
            out.append(cur)
            cur = ""
        cur = f"{cur} {sentence}".strip()
    return out + ([cur] if cur else [])


def ref_of(text: str) -> str | None:
    m = HEADING.match(text)
    return re.sub(r"\s+", "", m.group(1)) if m else None


def chunk(text: str) -> list[dict]:
    """Returns [{"text", "section_ref"}]. A block that starts with "Section n" or "Rule n" opens a new chunk; the blocks after it join it until it is full."""
    out: list[dict] = []
    ref, cur = None, ""
    for block in (b.strip() for b in re.split(r"\n\s*\n", text)):
        if not block:
            continue
        head = ref_of(block)
        if head is not None or (cur and len(cur) + len(block) + 2 > MAX_CHARS):
            if cur:
                out += [{"text": t, "section_ref": ref} for t in _split_long(cur)]
            cur, ref = "", head if head is not None else ref
        cur = f"{cur}\n\n{block}".strip()
    if cur:
        out += [{"text": t, "section_ref": ref} for t in _split_long(cur)]
    return out
