"""Cleaning that every match tier shares. Raw text is never overwritten; callers keep it beside these values."""
import re
from decimal import ROUND_HALF_UP, Decimal

from ..gstin import valid

# The portal's invoice-number rule: up to 16 characters, letters, digits, slash and hyphen.
INVOICE_NUMBER = re.compile(r"[A-Za-z0-9/-]{1,16}")


def gstin(raw: str) -> tuple[str, bool]:
    g = raw.strip().upper()
    return g, valid(g)


def invno(raw: str) -> tuple[str, bool]:
    n = raw.strip()
    return n, bool(INVOICE_NUMBER.fullmatch(n))


def paise(amount: Decimal) -> Decimal:
    return Decimal(amount).quantize(Decimal("0.01"), ROUND_HALF_UP)
