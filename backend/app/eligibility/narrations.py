"""Made-up ledger and narration lines with the category a person would give them. Synthetic: no real company's books.

Three kinds of data: `generate` (train and held-out, drawn from the same phrase pools with different seeds), and `SHIFTED`, hand-written lines
in wording the pools do not contain, including Hindi-English and abbreviations. The shifted set is used by nothing but scoring.
"""
import random

SPLITS = {"train": (1, 2, 3), "heldout": (11, 12)}

LEDGERS = {
    "MOTOR_VEHICLE": ["Motor vehicle repairs", "Vehicle expenses", "Repairs and maintenance", "Misc expenses"],
    "FOOD_BEVERAGE": ["Staff food and beverages", "Staff welfare", "Misc expenses", "Admin expenses"],
    "CLUB_MEMBERSHIP": ["Club membership", "Staff welfare", "Misc expenses", "Admin expenses"],
    "CONSTRUCTION": ["Repairs and maintenance", "Capital work", "Admin expenses", "Misc expenses"],
    "NONE": ["Raw materials", "Freight", "Office supplies", "Repairs and maintenance", "Professional fees", "Misc expenses", "Admin expenses"],
}
PHRASES = {
    "MOTOR_VEHICLE": {
        "en": ["Car repair and servicing", "Petrol for company car", "Vehicle insurance premium", "Motor car tyres and battery", "Taxi hire for director", "Annual servicing of staff car"],
        "hi_en": ["gaadi ki repairing", "car me petrol bharwaya", "gaadi ka insurance", "car ki servicing ka bill", "diesel gaadi ke liye"],
        "abbr": ["veh repair", "car svc", "MV insur.", "petrl - car", "veh. tyres"]},
    "FOOD_BEVERAGE": {
        "en": ["Lunch for staff", "Tea and snacks for meeting", "Catering charges for event", "Food and beverages for guests", "Canteen food supply", "Restaurant bill team dinner"],
        "hi_en": ["staff ka lunch", "chai nashta meeting ke liye", "party ka catering", "mehmano ke liye khana", "canteen ka khana"],
        "abbr": ["F&B exp", "catering chgs", "lunch - staff", "tea snks", "food & bev."]},
    "CLUB_MEMBERSHIP": {
        "en": ["Club membership fee", "Gym membership for staff", "Health club annual fees", "Fitness centre subscription", "Sports club entrance fee", "Country club dues"],
        "hi_en": ["club ki fees", "gym membership ka paisa", "health club ka subscription", "fitness center ki membership", "club ka chanda"],
        "abbr": ["club memb.", "gym fee", "fitness subs", "memb. fee club", "hlth club fee"]},
    "CONSTRUCTION": {
        "en": ["Construction of factory building", "Civil works at plant", "Building construction contractor bill", "Construction of office premises", "Cement and steel for building construction", "Works contract for new shed"],
        "hi_en": ["building ka construction", "factory ka civil kaam", "naya shed banane ka kharcha", "contractor ka construction bill", "plant me building ka kaam"],
        "abbr": ["const. work", "civil wrk", "bldg constr.", "constrn of shed", "civ. contractor"]},
    "NONE": {
        "en": ["Raw material purchase", "Freight inward", "Packing materials", "Office stationery", "Machinery repair and maintenance", "Professional fees for audit", "Electricity charges", "Software subscription"],
        "hi_en": ["kachcha maal ki kharid", "freight ka bill", "packing ka saman", "stationery ka kharcha", "machine ki repairing", "audit ki fees"],
        "abbr": ["RM purchase", "frt inward", "pkg matl", "stn exp", "m/c maint.", "prof. fees", "elec chgs"]},
}
STYLE_WEIGHTS = (("en", .6), ("hi_en", .2), ("abbr", .2))
SUFFIXES = ("", "", "", " inv 4821", " - Nov", " bill no 77", " (ref 12)")


def _typo(rng: random.Random, s: str) -> str:
    words = s.split()
    if len(words) > 1 and rng.random() < .15:
        words.pop(rng.randrange(len(words)))
    if rng.random() < .12:
        i = rng.randrange(len(words)); w = words[i]
        if len(w) > 3:
            j = rng.randrange(1, len(w) - 1)
            words[i] = w[:j] + w[j + 1:]
    return " ".join(words)


def text_of(ledger: str, narration: str) -> str:
    return f"{ledger} | {narration}"


def generate(seed: int, n: int) -> list[dict]:
    rng = random.Random(seed)
    out = []
    for i in range(n):
        label = list(PHRASES)[i % len(PHRASES)]
        style = rng.choices([s for s, _ in STYLE_WEIGHTS], [w for _, w in STYLE_WEIGHTS])[0]
        narration = _typo(rng, rng.choice(PHRASES[label][style])) + rng.choice(SUFFIXES)
        out.append({"ledger": rng.choice(LEDGERS[label]), "narration": narration, "label": label, "tag": style})
    return out


def split(name: str, n: int = 300) -> list[dict]:
    return [r for s in SPLITS[name] for r in generate(s, n)]


# Hand-written, in wording the pools above do not contain. tag: en (new wording), hi_en (Hindi-English), abbr (abbreviations).
_S = [
    ("MOTOR_VEHICLE", [
        ("en", "Misc expenses", "Replacement tyres for the managing director's sedan"), ("en", "Admin", "Annual insurance renewal - company Innova"),
        ("en", "Travel", "Cab fare reimbursement, hatchback service centre bill"), ("en", "Vehicle expenses", "Fuel card top up for staff cars"),
        ("hi_en", "Misc expenses", "gaadi ka service aur oil change"), ("hi_en", "Repairs and maintenance", "sahab ki car ka dent paint"),
        ("hi_en", "Admin", "company car ke tyre badle"), ("hi_en", "Misc", "driver ki gaadi me petrol"),
        ("abbr", "Repairs", "veh. repair & wash chg"), ("abbr", "Vehicle exp", "MV insurance renew"),
        ("abbr", "Misc", "car svc / alignmnt"), ("abbr", "Admin", "dsl for co. car")]),
    ("FOOD_BEVERAGE", [
        ("en", "Staff welfare", "Working lunch for the visiting audit team"), ("en", "Admin", "Sweets and snacks for Diwali gathering"),
        ("en", "Misc expenses", "Tea coffee and biscuits for office pantry"), ("en", "Events", "Catering for annual day dinner"),
        ("hi_en", "Staff welfare", "staff ke liye chai nashta"), ("hi_en", "Misc", "diwali party ka khana catering"),
        ("hi_en", "Admin", "meeting me samosa aur chai"), ("hi_en", "Welfare", "office me lunch ka bill"),
        ("abbr", "Staff welf.", "F&B for annual mtg"), ("abbr", "Misc", "tea/snk office"),
        ("abbr", "Events", "catrg - dinner"), ("abbr", "Admin", "cafeteria bev. supplies")]),
    ("CLUB_MEMBERSHIP", [
        ("en", "Admin", "Annual subscription to Willingdon sports club"), ("en", "Staff welfare", "Corporate gym membership for directors"),
        ("en", "Misc expenses", "Health club entrance fee"), ("en", "Admin", "Yoga studio membership quarterly"),
        ("hi_en", "Misc", "club ki membership ki fees"), ("hi_en", "Staff welfare", "gym ka membership renew"),
        ("hi_en", "Admin", "director ke liye health club subscription"), ("hi_en", "Misc", "swimming club ka annual chanda"),
        ("abbr", "Admin", "gym memb. renewal"), ("abbr", "Misc", "club subs - Q3"),
        ("abbr", "Staff", "fitness ctr annl fee"), ("abbr", "Admin", "memb fee, sports clb")]),
    ("CONSTRUCTION", [
        ("en", "Repairs and maintenance", "Building a new warehouse extension at plant 2"), ("en", "Capital work", "Civil work for factory shed"),
        ("en", "Admin", "Interior fit-out contractor, new office floor"), ("en", "Repairs", "Reconstruction of boundary wall"),
        ("hi_en", "Repairs and maintenance", "naye godown ka construction kaam"), ("hi_en", "Capital", "factory me civil kaam ka bill"),
        ("hi_en", "Admin", "office ki flooring aur interior kaam"), ("hi_en", "Misc", "boundary wall banwane ka kharcha"),
        ("abbr", "Capex", "civ. wrk - plant bldg"), ("abbr", "R&M", "const. of shed"),
        ("abbr", "Admin", "office intr. fitout"), ("abbr", "Capex", "bldg ext. contractor RA bill")]),
    ("NONE", [
        ("en", "Raw materials", "Steel coils purchased for production"), ("en", "Freight", "Freight charges for dispatch to Pune"),
        ("en", "Office supplies", "Printer cartridges and paper"), ("en", "Repairs and maintenance", "Annual maintenance of CNC machine"),
        ("hi_en", "Raw materials", "maal ka freight transport charges"), ("hi_en", "Office supplies", "stationery aur printer ka toner"),
        ("hi_en", "Repairs and maintenance", "machine ki repairing aur oil"), ("hi_en", "Professional fees", "CA ko audit fees"),
        ("abbr", "Prof fees", "legal fee - agrmt drafting"), ("abbr", "Pkg", "pkng matl - cartons"),
        ("abbr", "R&M", "m/c repair spares"), ("abbr", "Office", "a4 paper / stn")]),
]
SHIFTED = [{"ledger": l, "narration": n, "label": label, "tag": tag} for label, rows in _S for tag, l, n in rows]
