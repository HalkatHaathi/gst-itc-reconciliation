"""Part D arithmetic: mixed-use reversal, the state split check and the buyer-number flag. Pure; every law number is passed in."""
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def q(x: Decimal) -> Decimal:
    return x.quantize(CENT, ROUND_HALF_UP)


def ratio(exempt: Decimal, total: Decimal) -> Decimal | None:
    return None if total <= 0 or exempt < 0 or exempt > total else exempt / total


def input_reversal(common_credit: Decimal, exempt: Decimal, total: Decimal) -> Decimal | None:
    r = ratio(exempt, total)
    return None if r is None else q(common_credit * r)


def capital_month_reversal(credit: Decimal, months: int, exempt: Decimal, total: Decimal) -> Decimal | None:
    """One month's share of a capital item's credit, times that month's exempt ratio."""
    r = ratio(exempt, total)
    return None if r is None or months <= 0 else q(credit / months * r)


def months_between(booked: str, period: str) -> int:
    """Whole months from the booking month to the period, both YYYY-MM."""
    return (int(period[:4]) - int(booked[:4])) * 12 + int(period[5:7]) - int(booked[5:7])


def months_ok(value) -> int | None:
    m = value.get("months") if isinstance(value, dict) else None
    return m if isinstance(m, int) and not isinstance(m, bool) and m > 0 else None


def split_ok(value) -> bool:
    return isinstance(value, dict) and value.get("same_state") == "cgst_sgst" and value.get("different_state") == "igst"


def state_of(gstin: str | None) -> str | None:
    return gstin[:2] if gstin and len(gstin) >= 2 and gstin[:2].isdigit() else None


def split_problem(buyer_state: str | None, supplier_state: str | None, igst: Decimal, cgst: Decimal, sgst: Decimal) -> str | None:
    """Only called once the rule table's split is usable. Within one state the tax is central plus state; across states it is integrated."""
    if not buyer_state or not supplier_state:
        return None
    if buyer_state == supplier_state:
        return "Charged IGST on a purchase within the state" if igst > 0 else None
    return "Charged CGST and SGST on a purchase from another state" if cgst > 0 or sgst > 0 else None
