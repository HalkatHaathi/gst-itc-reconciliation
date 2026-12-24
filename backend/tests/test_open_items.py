"""The open items register (OPEN_ITEMS.md) is read here so it cannot rot unnoticed.
A probe returns True while the limitation still holds. If one fails, the item is probably resolved: update or remove it in the register."""
import importlib.util
import json
import re
from pathlib import Path

import pytest

DOC = Path(__file__).resolve().parent.parent / "OPEN_ITEMS.md"
FIELDS = ("Kind", "What", "Build on it", "Check")
KINDS = {"Housekeeping", "Needs CA", "Needs owner", "Not run", "Not built", "Limit", "Assumption", "Decision", "Done"}
TICKETS_WITH_CAVEATS = {"all", "01", *(f"{n:02d}" for n in range(10, 25))}


def items():
    text = DOC.read_text()
    out = []
    for block in re.split(r"(?m)^### ", text)[1:]:
        head, *rest = block.strip().split("\n")
        m = re.match(r"(OI-\d{3}) · ticket (\w+) · (.+)", head)
        assert m, f"Bad heading: {head}"
        fields = {k: v.strip() for k, v in (re.match(r"- \*\*(.+?):\*\* (.*)", l).groups() for l in rest if l.startswith("- **"))}
        out.append({"id": m[1], "ticket": m[2], "title": m[3], **fields})
    return out


def test_the_register_exists_and_every_item_is_complete():
    its = items()
    assert len(its) >= 40
    ids = [i["id"] for i in its]
    assert ids == [f"OI-{n:03d}" for n in range(1, len(ids) + 1)]  # unique, in order, no gaps
    for i in its:
        assert all(i.get(f) for f in FIELDS), f"{i['id']} is missing a field"
        assert i["Kind"] in KINDS, f"{i['id']} has an unknown kind {i['Kind']}"


def test_every_ticket_that_has_caveats_is_represented():
    seen = {i["ticket"] for i in items()}
    assert TICKETS_WITH_CAVEATS <= seen, f"No item for tickets {sorted(TICKETS_WITH_CAVEATS - seen)}"


# ---- probes: True while the limitation still holds ----

def seed_all_needs_ca():
    from app.rules import table
    return all(s[2] in ("Needs CA", "Unverified lead") for s in table.SEED if s[0] not in table.STANDARD)


def bge_m3_absent():
    return importlib.util.find_spec("FlagEmbedding") is None


def shifted_set_small():
    cases = json.loads((Path(__file__).resolve().parent.parent / "app" / "world" / "shifted_cases.json").read_text())["cases"]
    return len(cases) < 100


def no_freshness_search_route():
    from app.main import app
    return not any("freshness" in p and "search" in p for p in app.openapi()["paths"])


def sign_off_part_d_only():
    from app.main import app
    return [p for p in app.openapi()["paths"] if p.endswith("/sign")] == ["/api/months/{month_id}/eligibility-d/sign"]


def scanned_pdf_unread():
    import io
    from fastapi import HTTPException
    from pypdf import PdfWriter
    from app.intake import photo_api
    w, out = PdfWriter(), io.BytesIO()
    w.add_blank_page(200, 200)
    w.write(out)
    try:
        photo_api._pdf_text(out.getvalue())
    except HTTPException:
        return True
    return False


def feed_is_simulated():
    from app.suppliers import api
    return "SIMULATED" in api.BANNER


PROBES = {f.__name__: f for f in (feed_is_simulated, seed_all_needs_ca, bge_m3_absent, shifted_set_small, no_freshness_search_route, sign_off_part_d_only, scanned_pdf_unread)}


def probed():
    return [(i["id"], re.sub(r"`", "", i["Probe"])) for i in items() if i.get("Probe")]


def test_every_probe_named_in_the_register_exists():
    assert probed(), "The register has no probes"
    assert [p for _, p in probed() if p not in PROBES] == []


@pytest.mark.parametrize("item_id,probe", probed())
def test_the_limitation_still_exists(item_id, probe):
    assert PROBES[probe](), f"{item_id}: probe {probe} no longer holds, so this item looks resolved. Update or remove it in OPEN_ITEMS.md."


def test_every_probe_in_this_file_is_used_by_an_item():
    assert set(PROBES) == {p for _, p in probed()}
