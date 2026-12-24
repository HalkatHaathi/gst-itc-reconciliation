"""Reads a typed notice into fields. Each field carries the exact text it came from, so a person can see where it was read; nothing is filled that the text does not say."""
import calendar
import re
from datetime import date

SUPPORTED = ("DRC-01C", "ASMT-10", "DRC-01")
MONTHS = {calendar.month_name[i].lower(): i for i in range(1, 13)}
_TYPE = re.compile(r"\b(?:GST[\s-]*)?(DRC|ASMT|REG|CMP)[\s-]*(\d{2})([A-Z])?\b")
_MONEY = re.compile(r"(?:₹|Rs\.?|INR)\s*([\d,]+(?:\.\d{1,2})?)")
_DATE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b|\b(\d{1,2})\s+([A-Za-z]{3,9})\s+(\d{4})\b")
_PERIOD = re.compile(r"(?:month of|period of|for)\s+([A-Za-z]{3,9})\s+(\d{4})", re.I)


class UnsupportedNotice(Exception):
    pass


def _month(word: str) -> int | None:
    return next((n for k, n in MONTHS.items() if k.startswith(word.lower()[:3])), None)


def _date(m) -> date | None:
    try:
        if m.group(1):
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        mo = _month(m.group(5))
        return date(int(m.group(6)), mo, int(m.group(4))) if mo else None
    except ValueError:
        return None


def _near(text: str, words: tuple, rx, window: int = 90):
    """The first match of rx within `window` characters after any of the words."""
    for w in words:
        for k in re.finditer(w, text, re.I):
            m = rx.search(text[k.end():k.end() + window])
            if m:
                return m
    return None


def parse(text: str) -> dict:
    """Returns {"type", "period", "stated_excess", "served_on", "deadline"}, each None or {"value", "quote"}. Raises UnsupportedNotice for a type that is not handled."""
    out = {k: None for k in ("type", "period", "stated_excess", "served_on", "deadline")}
    t = _TYPE.search(text)
    if t:
        name = f"{t.group(1)}-{t.group(2)}{t.group(3) or ''}"
        if name not in SUPPORTED:
            raise UnsupportedNotice(f"Notice type {name} is not supported. Supported: {', '.join(SUPPORTED)}. Nothing was read.")
        out["type"] = {"value": name, "quote": t.group(0)}
    p = _PERIOD.search(text)
    if p and _month(p.group(1)):
        out["period"] = {"value": f"{p.group(2)}-{_month(p.group(1)):02d}", "quote": p.group(0)}
    else:
        q = re.search(r"\b(\d{4})-(\d{2})\b", text)
        if q:
            out["period"] = {"value": q.group(0), "quote": q.group(0)}
    m = _near(text, (r"excess",), _MONEY)
    if m:
        out["stated_excess"] = {"value": m.group(1).replace(",", ""), "quote": m.group(0)}
    for key, words in (("served_on", (r"dated", r"date of (?:the )?notice", r"issued on")), ("deadline", (r"on or before", r"reply (?:by|on)", r"respond by", r"\bby\b"))):
        d = _near(text, words, _DATE, 40)
        if d and _date(d):
            out[key] = {"value": _date(d).isoformat(), "quote": d.group(0)}
    return out
