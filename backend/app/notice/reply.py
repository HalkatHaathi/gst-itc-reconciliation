"""The reply draft: a template that states only recomputed facts, and the checks that decide whether it may be marked ready. No model is needed to state facts."""
import re

from ..explain.second import numbers_supported

PREDICTIONS = re.compile(
    r"will be (?:dropped|dismissed|set aside|allowed|accepted)|should be (?:dropped|dismissed|set aside)|no (?:tax )?liability|not liable|we are confident|certain(?:ly)? (?:to|that)|"
    r"bound to|will succeed|ought to be|entitled to (?:relief|credit)|(?:demand|notice) is (?:wrong|invalid|illegal|unlawful|baseless)|without merit", re.I)
REF = re.compile(r"\b(?:section|rule)\s+\d+[a-z]*(?:\(\w+\))*", re.I)


def facts(n: dict, months: list, total: dict, invoices: list, difference: str | None) -> str:
    bits = [n["period"], n["type"], n["head"], *(str(n.get(k) or "") for k in ("stated_excess",)), difference or ""]
    for m in months:
        bits += [m["period"], m["claimed"], m["supported"], m["excess"], m["unclaimed"]]
    bits += list(total.values())
    for i in invoices:
        bits += [i["invoice_no"], i["gstin"], i["excess"], i["belongs_to"], str(i.get("portal_month") or ""), i["invoice_date"]]
    return "\n".join(bits)


def draft(n: dict, months: list, total: dict, invoices: list, difference: str | None, cites: list[dict]) -> str:
    L = [f"Reference: {n['type']} for {n['period']} (tax head: {n['head']}).", "",
         "Facts, recomputed from our purchase register and the portal copy we hold:", ""]
    L += [f"- {m['period']}: credit claimed {m['claimed']}, supported by the portal {m['supported']}, excess {m['excess']}, offered on the portal and not claimed {m['unclaimed']}" for m in months]
    L += ["", f"Across these months: claimed {total['claimed']}, supported {total['supported']}, excess {total['excess']}, offered and not claimed {total['unclaimed_on_portal']}, net excess {total['net_excess']}."]
    if n.get("stated_excess") is not None and difference is not None:
        L.append(f"The notice states an excess of {n['stated_excess']}. Our recomputation for {n['period']} differs from that figure by {difference}.")
    L += ["", f"Invoices behind the excess in {n['period']}:"]
    L += [f"- {i['invoice_no']} (supplier {i['gstin']}): excess {i['excess']}; belongs to {i['belongs_to']}. {i['what']}." for i in invoices] or ["- None."]
    if cites:
        L += ["", "Legal references:"] + [f"[{k}] {c['title']}: \"{c['quote']}\"" for k, c in enumerate(cites, 1)]
    L += ["", "We submit these facts for the officer's consideration and will provide supporting documents on request."]
    return "\n".join(L)


def check(body: str, fact_text: str, cites: list[dict], verified: dict) -> list[str]:
    """`cites` are the stored citations (with their chunk text), `verified` the result of the law corpus check."""
    if not body.strip():
        return ["empty"]
    p = []
    if not numbers_supported(body.replace("₹", " "), {fact_text: ""}, " ".join(f"{c.get('title', '')} {c.get('quote', '')} {c.get('text', '')}" for c in cites)):
        p.append("number_not_in_the_recompute")
    p += [f"unresolved_citation:{u['chunk_id']}" for u in verified["unresolved"]]
    p += [f"stale_citation:{u['chunk_id']}" for u in verified["stale"]]
    nums = {int(m) for m in re.findall(r"\[(\d+)\]", body)}
    p += [f"marker_without_citation:[{k}]" for k in sorted(nums) if not 1 <= k <= len(cites)]
    pool = " ".join(" ".join(c.get("text", "").lower().split()) for c in cites)
    norm = lambda s: re.sub(r"\s+", "", s.lower())
    p += [f"uncited_reference:{r}" for r in sorted({norm(m.group(0)) for m in REF.finditer(body)}) if r not in re.sub(r"\s+", "", pool)]
    if PREDICTIONS.search(body):
        p.append(f"predicts_an_outcome:{PREDICTIONS.search(body).group(0).lower()}")
    return p
