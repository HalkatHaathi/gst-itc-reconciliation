"""The category vocabulary the classifier chooses from. These are labels, not law.

Which of them is blocked, and under what exceptions, is the value of the rule `blocked_credit_list_17_5` (a standard rule, not checked by a CA until one verifies it).
The four listed categories follow the research document's examples; the document says its list is not complete, so a CA may extend it.
"""
import re

CATEGORIES = {
    "MOTOR_VEHICLE": "Motor vehicles: buying, hiring, fuel, insurance, repair or servicing of cars and similar vehicles.",
    "FOOD_BEVERAGE": "Food, beverages and catering: meals, tea and snacks, canteen, party or event catering.",
    "CLUB_MEMBERSHIP": "Club, health club, gym or fitness memberships and fees.",
    "CONSTRUCTION": "Construction of buildings or other immovable property: civil works, sheds, interior work on premises.",
    "NONE": "None of the above: ordinary business purchases such as raw material, freight, stationery, machinery repair, professional fees.",
}
UNKNOWN = "There is not enough in the ledger and narration to tell. Choose this rather than guess."
LISTED = tuple(k for k in CATEGORIES if k != "NONE")


def norm_ledger(name: str) -> str:
    return re.sub(r"\s+", " ", name).strip().lower()
