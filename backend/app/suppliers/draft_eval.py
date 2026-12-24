"""Does the automatic check catch bad drafts and leave good ones alone? Made-up chase items, plain templates in both languages as the good drafts,
and each kind of bad draft made by damaging a good one."""
import random

from . import drafts

PERIOD = "2026-11"


def items(n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    out = []
    for k in range(n):
        out.append({"supplier_name": f"Supplier {k} Traders", "ask_type": rng.choice(list(drafts.ASKS)),
                    "invoices": [{"invoice_no": f"INV/{rng.randint(10, 99)}/{rng.randint(1000, 9999)}", "tax": f"{rng.randint(1000, 90000)}.{rng.randint(0, 99):02d}"} for _ in range(rng.randint(1, 6))]})
    return out


def damage(rng: random.Random, kind: str, item: dict, text: str, lang: str) -> str:
    inv = item["invoices"][0]
    if kind == "drops_an_invoice":
        return text.replace(inv["invoice_no"], "the invoice")
    if kind == "invents_an_amount":
        return text + "\nOutstanding dues: 47500.00"
    if kind == "wrong_ask":
        other = rng.choice([t for t in drafts.TOKENS if t != drafts.ASKS[item["ask_type"]][0]])
        tok = drafts.ASKS[item["ask_type"]][0]
        return text.replace(tok, other)
    if kind == "accuses":
        return text + ("\nYou have defaulted on your filings." if lang == "en" else "\nआपने जानबूझकर चोरी की है।")
    if kind == "wrong_language":  # the other language's plain template, same invoices and ask
        return drafts.template(item, PERIOD, "hi" if lang == "en" else "en", "polite", "Accounts team")
    raise ValueError(kind)


KINDS = ("drops_an_invoice", "invents_an_amount", "wrong_ask", "accuses", "wrong_language")


def run(n: int = 200, seed: int = 5) -> dict:
    rng = random.Random(seed)
    good = bad = false_reject = 0
    caught = {k: [0, 0] for k in KINDS}
    for it in items(n, seed):
        for lang in ("en", "hi"):
            for tone in ("polite", "firm"):
                text = drafts.template(it, PERIOD, lang, tone, "Accounts team")
                good += 1
                false_reject += bool(drafts.check(text, it, PERIOD, lang))
                for k in KINDS:
                    d = damage(rng, k, it, text, lang)
                    if d == text:
                        continue
                    caught[k][1] += 1
                    caught[k][0] += bool(drafts.check(d, it, PERIOD, lang))
    return {"synthetic": True, "good_drafts": good, "good_drafts_rejected": false_reject, "bad_drafts": {k: {"made": v[1], "caught": v[0]} for k, v in caught.items()},
            "note": "Made-up items; bad drafts are good ones with one deliberate fault. This tests the check, not any model's drafting."}
