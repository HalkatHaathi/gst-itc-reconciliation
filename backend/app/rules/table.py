"""The rule table: changeable law values, effective-dated and source-linked. Code reads them only through lookup().

Three kinds of row:
 * Standard rule: the same for every business. The value was read from the official text named in the row, on the day named in it, and is
   used at once, labelled as not checked by a CA.
 * Needs CA: no value. This project could not settle it from an official text, or it depends on facts only an expert can weigh. Nobody guesses.
 * Verified: a CA resolved it (rules/api.py), which records who, when and which source. It applies to that CA's own company only.
"""
from dataclasses import dataclass
from datetime import date

from psycopg.types.json import Jsonb

BASE = date(2017, 7, 1)  # GST start; the real effective date is set by the CA when they verify
OFFICIAL = "https://www.cbic-gst.gov.in/"
PORTAL = "https://www.gst.gov.in/"
NOTE = "Starting point only. The CA records the exact page they checked."

ACT = "https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/acts/2017_CGST_act/active/chapter5/"
READ_ON = "21 December 2026"
STANDARD_REASON = f"Read from the official text on {READ_ON}. Not checked by a CA."

# key -> (value, the day this wording took effect, official page, what the page says)
STANDARD = {
    "section_16_4_deadline": ({"month": 11, "day": 30}, date(2022, 10, 1), ACT + "section16_v1.00.html",
                              "CGST Act, section 16(4): 30 November after the financial year ends, or the day the annual return is filed if that is earlier."),
    "rule_37_days": ({"days": 180}, date(2022, 10, 1), ACT + "section16_v1.00.html",
                     "CGST Act, section 16(2), second proviso, with CGST rule 37. Reverse-charge purchases are outside this rule."),
    "blocked_credit_list_17_5": ({
        "categories": ["MOTOR_VEHICLE", "FOOD_BEVERAGE", "CLUB_MEMBERSHIP", "CONSTRUCTION", "PERSONAL"],
        "questions": {
            "MOTOR_VEHICLE": "Is this for a car or similar vehicle with 13 seats or fewer (buying, hiring, insuring or repairing it)? Choose \"Stock or expenses for the business\" if it carries goods, or if you sell, rent out for passengers or teach driving with it.",
            "FOOD_BEVERAGE": "Is this for food, drinks or catering for yourself or your staff? Choose \"Stock or expenses for the business\" if you sell food or catering, or if a law makes you provide it to staff.",
            "CLUB_MEMBERSHIP": "Is this a club, gym or fitness membership? Choose \"Stock or expenses for the business\" if a law makes you provide it to staff.",
            "CONSTRUCTION": "Is this for building, extending or renovating your own shop, office or other property? Choose \"Stock or expenses for the business\" if you build for customers, if it is for fixing machinery in place, or if it is a small repair you treat as an expense.",
        }}, date(2019, 2, 1), ACT + "section17_v1.00.html",
        "CGST Act, section 17(5). The list in the Act is longer: it also covers, for example, gifts and lost goods."),
}

SEED = [
    ("section_16_4_deadline", "Last date to claim credit on an invoice (Section 16(4)).", "Needs CA",
     "", OFFICIAL),
    ("blocked_credit_list_17_5", "Purchases whose credit is blocked (Section 17(5)).", "Needs CA",
     "The research document could not settle the current list.", OFFICIAL),
    ("gst_rates_post_2025_09", "Tax rates after the September 2025 changes.", "Needs CA",
     "The research document could not settle the rates after September 2025.", OFFICIAL),
    ("itc_locking_gstr3b", "Whether and how credit is locked in the GSTR-3B return.", "Needs CA",
     "The research document could not settle the locking status.", PORTAL),
    ("claim_comparison_threshold", "Level of credit claimed above what the portal supports at which a return is flagged (Rule 88D).", "Needs CA",
     "The research document did not give the thresholds.", OFFICIAL),
    ("ims_cutoff_day", "Day of the month by which records left untouched in the invoice management screen are treated as accepted.", "Needs CA",
     "The research document names a day but a CA has not confirmed it.", PORTAL),
    ("ims_credit_note_pending", "Whether a credit note may be kept pending in the invoice management screen.", "Needs CA",
     "The research document could not settle how credit notes are treated.", PORTAL),
    ("eway_threshold", "Invoice value above which an e-way bill is expected for movement of goods.", "Needs CA",
     "The research document does not give the current value; a CA must confirm.", OFFICIAL),
    ("notice_reply_days", "Number of days allowed to reply to a notice, counted from the day it is served: one number, or one for each notice type such as {\"DRC-01C\": 7, \"ASMT-10\": 30}.", "Needs CA",
     "The research document gives a number of days but a CA has not confirmed it.", OFFICIAL),
    ("capital_goods_months", "Number of months over which credit on capital goods is spread for the mixed-use reversal.", "Needs CA",
     "The research document gives the spread but a CA has not confirmed it.", OFFICIAL),
    ("tax_split_by_state", "Which tax applies to a purchase within one state and across states.", "Needs CA",
     "The research document describes the split; a CA must confirm.", OFFICIAL),
    ("isd_common_services_from", "Date from which common services must be distributed through an input service distributor.", "Needs CA",
     "The research document gives a date but a CA has not confirmed it.", OFFICIAL),
    ("rcm_notified_services", "Services on the notified reverse-charge list.", "Needs CA",
     "The research document does not give the current notified list.", OFFICIAL),
    ("rcm_section_9_4", "Supplies from unregistered persons that are reverse charge under Section 9(4) today.", "Needs CA",
     "The research document says the scope is narrow today (residential real estate promoters); a CA must confirm.", OFFICIAL),
    ("rule_37_days", "Days after the invoice date within which the supplier must be paid, or the credit is reversed.", "Needs CA",
     "The research document describes the rule but a CA has not confirmed the period.", OFFICIAL),
    ("rule_37a_cutoff", "The date, after the financial year end, from which credit on invoices whose supplier has not paid the tax is reversed.", "Needs CA",
     "The research document says a CA must confirm how this rule applies.", OFFICIAL),
    ("return_changes_2027_04", "Proposed return changes from April 2027.", "Unverified lead",
     "A recommendation in the research document, not law. Do not rely on it until a CA confirms it.", PORTAL),
]


def seed(conn):
    """Shared rows only. A company's own rows, made by its CA, are never touched here."""
    for key, desc, state, reason, url in SEED:
        value, since, note = None, BASE, NOTE
        if key in STANDARD:
            value, since, url, note = STANDARD[key]
            state, reason = "Standard rule", STANDARD_REASON
            conn.execute("delete from rule where key = %s and tenant_id is null and effective_from <> %s", (key, since))
        conn.execute(
            "insert into rule (key, description, value, state, state_reason, source_url, source_note, effective_from) values (%s, %s, %s, %s, %s, %s, %s, %s)"
            " on conflict (tenant_id, key, effective_from) do update set description = excluded.description, value = excluded.value, state = excluded.state,"
            " state_reason = excluded.state_reason, source_url = excluded.source_url, source_note = excluded.source_note",
            (key, desc, Jsonb(value) if value is not None else None, state, reason, url, note, since))


# A company's own rows for a rule, retired ones included, replace every shared row for that rule. Needs the parameter t (the tenant).
MINE = ("(r.tenant_id = %(t)s or (r.tenant_id is null and not exists (select 1 from rule o where o.key = r.key and o.tenant_id = %(t)s)))")


def own(conn, tenant_id: int, key: str) -> None:
    """Copies the shared rows for a rule to one company, so what its CA decides changes nothing for anybody else."""
    if not conn.execute("select 1 from rule where key = %s and tenant_id = %s limit 1", (key, tenant_id)).fetchone():
        conn.execute(
            "insert into rule (tenant_id, key, description, value, effective_from, effective_to, source_url, source_note, state, state_reason, check_by)"
            " select %s, key, description, value, effective_from, effective_to, source_url, source_note, state, state_reason, check_by from rule"
            " where key = %s and tenant_id is null and retired_at is null", (tenant_id, key))


@dataclass
class Rule:
    key: str
    state: str
    value: object = None
    reason: str = ""

    @property
    def usable(self) -> bool:
        """Only a value a CA verified, or a standard rule read from the official text, may drive a recommendation."""
        return self.state in ("Verified", "Standard rule")


def lookup(conn, key: str, as_of: date, tenant_id: int) -> Rule:
    rows = conn.execute(f"select * from rule r where key = %(k)s and retired_at is null and {MINE} order by effective_from desc", {"k": key, "t": tenant_id}).fetchall()
    for r in rows:
        if r["effective_from"] <= as_of and (r["effective_to"] is None or r["effective_to"] >= as_of):
            return Rule(key, r["state"], r["value"], r["state_reason"])
    if any(r["effective_to"] is not None and r["effective_to"] < as_of for r in rows):
        return Rule(key, "Stale", None, "The only rows for this rule ended before the date asked about")
    return Rule(key, "Could not check", None, "No row covers this date")
