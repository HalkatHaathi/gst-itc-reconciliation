"""The false-positive removal measure, on synthetic rows with known answers. Rule lists here are made up for the exercise, not law."""
import random

from ..rules.table import Rule
from . import rcm

LISTED = ["Freight (GTA)", "Legal fees", "Security services"]
OTHER_LEDGERS = ["Office supplies", "Stationery", "Freight inward", "Repairs", "Software"]
SAYING = ["Reverse charge purchase", "RCM paid in cash", "Bought under reverse charge from a small shop"]
ORDINARY = ["Monthly stationery", "Courier charges", "Annual maintenance", "Laptop bags"]


def run(n: int = 300, seed: int = 1) -> dict:
    rng = random.Random(seed)
    rows, known, imports = [], {}, {}
    for i in range(n):
        kind = rng.choices(["import", "rcm_listed", "rcm_narration", "ordinary"], [2, 2, 2, 5])[0]
        led = rng.choice(OTHER_LEDGERS)
        narr, no = rng.choice(ORDINARY), f"INV-{i}"
        if kind == "import":
            no = f"BOE/{rng.randint(1000000, 9999999)}"
            imports[rcm.key(no)] = {"boe_no": no}
        elif kind == "rcm_listed":
            led = rng.choice(LISTED)
        elif kind == "rcm_narration":
            narr = rng.choice(SAYING)
        elif rng.random() < .4:
            led = rng.choice(LISTED[:1] + ["Freight inward"])  # look-alike ledgers; only an exact listed ledger counts
            if led in LISTED:
                led = "Freight inward"
        rows.append(rcm.Row(i, no, "", led, narr, 0))
        known[i] = kind
    on = Rule("x", "Verified", {"ledgers": LISTED}, "")
    off = Rule("x", "Verified", {"ledgers": []}, "")
    got = rcm.identify(rows, imports, on, off, lambda r: rcm.ask(r.ledger, r.narration))
    want = {i for i, k in known.items() if k != "ordinary"}
    hit = want & set(got)
    wrong = set(got) - want
    return {"rows": n, "planted": len(want), "removed": len(hit), "share_removed": round(len(hit) / len(want), 4),
            "ordinary_removed_wrongly": len(wrong), "ordinary_total": n - len(want)}
