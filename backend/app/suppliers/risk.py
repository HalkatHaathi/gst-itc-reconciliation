"""Supplier risk: features from what is known before the month, three scorers, and the chase list. Pure."""
from dataclasses import dataclass, field
from decimal import Decimal

FEATURES = ("late_rate", "recency", "cancelled", "quarterly", "missing_share", "feed_unfiled", "feed_unknown", "mandated_no_irn")


@dataclass
class Supplier:
    gstin: str
    name: str = ""
    status: str = "unknown"
    scheme: str = "regular"
    frequency: str = "monthly"
    einvoice_mandated: bool = False
    late_history: list = field(default_factory=list)  # oldest first, True = filed late that month
    missing_history: list = field(default_factory=list)  # share of that month's invoices not on the portal
    feed: str = "unknown"  # filed | not_filed | unknown, for the month in question
    irn_missing_share: float = 0.0


def features(s: Supplier) -> list[float]:
    h = s.late_history
    late_rate = sum(h) / len(h) if h else 0.0
    ago = next((i for i, late in enumerate(reversed(h)) if late), None)
    return [late_rate, 0.0 if ago is None else 1.0 / (1 + ago), float(s.status == "cancelled"), float(s.frequency == "quarterly"),
            sum(s.missing_history) / len(s.missing_history) if s.missing_history else 0.0, float(s.feed == "not_filed"), float(s.feed == "unknown"),
            s.irn_missing_share if s.einvoice_mandated else 0.0]


WEIGHTS = (0.4, 0.0, 1.0, 0.1, 0.3, 0.25, 0.05, 0.2)  # written down before looking at any result, never tuned


def rules_score(f: list[float]) -> float:
    return min(1.0, sum(w * x for w, x in zip(WEIGHTS, f)))


def recency_score(f: list[float]) -> float:
    return f[1]


def reasons(s: Supplier) -> list[str]:
    f = features(s)
    out = []
    if s.status == "cancelled":
        out.append("Supplier is marked cancelled")
    if s.late_history and f[0] > 0:
        out.append(f"Filed late in {sum(s.late_history)} of the last {len(s.late_history)} months")
    if f[1] >= 0.5:
        out.append("Filed late last month")
    if s.frequency == "quarterly":
        out.append("Files quarterly; invoices need the optional monthly facility")
    if f[4] > 0.05:
        out.append(f"{f[4]:.0%} of its invoices were missing from the portal in earlier months")
    if s.feed == "not_filed":
        out.append("Not seen to have filed yet (simulated feed)")
    if s.feed == "unknown":
        out.append("The simulated feed cannot see this supplier")
    if s.einvoice_mandated and s.irn_missing_share > 0:
        out.append("Invoices above the e-invoice size have no IRN")
    return out


@dataclass
class Inv:
    book_id: int
    invoice_no: str
    supplier_gstin: str
    total: Decimal
    tax: Decimal
    irn: str | None = None
    has_eway: bool = False
    invoice_value_for_eway: Decimal | None = None


def ask_type(s: Supplier, irn_flag: bool, gstin_ok: bool, reported: bool = False) -> str:
    if s.status == "cancelled":
        return "ask_ca"
    if not gstin_ok:
        return "fix_gstin"
    if irn_flag:
        return "issue_irn"
    if reported or s.feed == "filed":  # they have filed, so asking them to file would be wrong: this invoice was left out
        return "add_invoice"
    return "use_iff" if s.frequency == "quarterly" else "file_gstr1"
