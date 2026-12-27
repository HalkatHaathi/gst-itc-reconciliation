"""Evidence for one exception: the items a cause may be justified by, each under a stable id.

Everything an explanation cites must be one of these ids. Anything else is rejected before a person sees it.
Item text never holds supplier names or GSTINs, so it is safe to send to a model.
"""
from ..match.exceptions import ExceptionRecord


def supplied(rec: ExceptionRecord, partner: dict | None, candidates: list[dict]) -> dict[str, str]:
    ev = {
        f"book:{rec.book_id}": f"Books entry {rec.invno}, taxable {rec.taxable}",
        "f:status": f"Matching status: {rec.status}",
        "f:gstin_valid": f"Supplier GSTIN passes the checksum: {rec.gstin_valid}",
        "f:invno_valid": f"Invoice number fits the 16-character format rule: {rec.invno_valid}",
    }
    if rec.duplicate:
        ev["f:duplicate"] = "The same supplier and invoice number appear more than once on one side"
    for field, d in sorted(rec.deltas.items()):
        ev[f"f:delta.{field}"] = f"{field} differs: portal minus books is {d}"
    if rec.date_delta_days is not None:
        ev["f:date_delta_days"] = f"Invoice dates differ by {rec.date_delta_days} days"
    if rec.proposal_tier:
        ev["f:proposal_tier"] = f"A probable match was proposed by tier {rec.proposal_tier}"
        ev["f:proposal_candidates"] = f"{rec.proposal_candidates} candidate(s) proposed"
    for p in ([partner] if partner else []) + candidates:
        ev[f"portal:{p['id']}"] = f"Portal entry {p['invoice_no']}, taxable {p['taxable']}"
    return ev


EXTRA = {
    "INV_VALUE_DIFF": ("f:delta.", "portal:"),
    "INV_NUMBER_FORMAT": ("f:proposal_tier", "portal:"),
    "BUY_MANUAL_ENTRY": ("f:proposal_tier", "portal:"),
    "BUY_PARTIAL_INVNO": ("f:proposal_tier", "portal:"),
    "INV_WRONG_GSTIN": ("f:gstin_valid", "f:proposal_tier", "portal:"),
    "INV_DUPLICATE": ("f:duplicate",),
    "TIM_PERIOD_MISMATCH": ("f:date_delta_days", "portal:"),
}


def select_citations(cause: str, ev: dict, book_id: int) -> list[str]:
    """The ids that support a cause: always the status and the books entry, plus the cause's own signals when present."""
    ids = ["f:status", f"book:{book_id}"]
    for prefix in EXTRA.get(cause, ()):
        ids += [k for k in ev if k.startswith(prefix) and k not in ids]
    return ids


def outside(cited: list[str], ev: dict) -> list[str]:
    return [c for c in cited if c not in ev]
