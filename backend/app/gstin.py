CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def checksum(first14: str) -> str:
    """The GSTIN check character: a base-36 Luhn-style sum over the first 14 characters."""
    total = 0
    for i, ch in enumerate(first14):
        p = CHARS.index(ch) * (1 if i % 2 == 0 else 2)
        total += p // 36 + p % 36
    return CHARS[(36 - total % 36) % 36]


def make_gstin(state: str, pan: str, entity: str = "1") -> str:
    body = f"{state}{pan}{entity}Z"
    return body + checksum(body)


def valid(gstin: str) -> bool:
    return len(gstin) == 15 and all(c in CHARS for c in gstin) and gstin[13] == "Z" and checksum(gstin[:14]) == gstin[14]
