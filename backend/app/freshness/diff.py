"""Compares two versions of a document paragraph by paragraph. Spacing and line breaks are ignored."""
import re

LIMIT = 50


def _paras(text: str) -> list[str]:
    return [p for p in (re.sub(r"\s+", " ", x).strip() for x in re.split(r"\n\s*\n", text)) if p]


def paragraphs(old: str, new: str) -> dict:
    a, b = _paras(old), _paras(new)
    sa, sb = set(a), set(b)
    return {"added": [p for p in b if p not in sa][:LIMIT], "removed": [p for p in a if p not in sb][:LIMIT]}
