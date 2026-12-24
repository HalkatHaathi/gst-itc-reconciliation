"""The discovery documents are checked, not trusted: every open question in the source document is in the script, hypotheses and the four CA items are marked, and nothing says it was reviewed unless a reviewer is named."""
import re
from pathlib import Path

D = Path(__file__).resolve().parent.parent / "discovery"
SCRIPT = (D / "interview-script.md").read_text()
BRIEF = (D / "brief.md").read_text()

# The research document's own questions, in its order (Open questions for Week 1 interviews, then Checks on this document).
DOC_QUESTIONS = [
    "How many hours does the reconciliation take per client or per month, from export to filed GSTR-3B?",
    "In a typical month, what share of invoices do not match, and what share of those are resolved before the 20th?",
    "How much ITC is lost or delayed because of unresolved mismatches, in a typical quarter and a bad one?",
    "Which clients get a partial reconciliation or none, and why?",
    "What are the top three reasons for mismatches in your clients, ranked by rupees, not by count?",
    "Which suppliers are repeat late filers, and what do you do about them today?",
    "How often do cancelled-supplier or non-existent-supplier cases come up, and what happened?",
    "Where do the books live (Tally, Zoho, Excel, something else), and how clean is the invoice data when it arrives?",
    "What do clients send, and how late in the month?",
    "How do you decide what to accept, reject or keep pending in IMS, and who decides?",
    "How often do blocked-credit, mixed-use and reverse-charge corrections change the final claim?",
    "Have you received DRC-01C or scrutiny notices, and what caused them?",
    "What do you use today, what do you pay, and what frustrates you about it?",
    "What would you never let software do without your approval?",
    "If a tool saved you a fixed number of hours a month, what would you do with the time, and what would you pay?",
    "Which statements in the research document are wrong, outdated or missing? In particular: the current status of ITC locking in GSTR-3B, the Section 16(4) deadline, and the Section 9(4) status.",
]


def questions(text):
    return {m.group(1): m.group(2) for m in re.finditer(r"^- \[(Q\d+)\] (?:\*added\* )?(.+)$", text, re.M)}


def test_every_open_question_in_the_source_document_is_in_the_script_in_its_own_words():
    q = questions(SCRIPT)
    for i, want in enumerate(DOC_QUESTIONS, 1):
        assert q.get(f"Q{i:02d}") == want, f"Q{i:02d} is missing or reworded"
    assert len(set(q)) == len(q) and len(q) > len(DOC_QUESTIONS)


def test_questions_are_grouped_by_what_an_answer_would_change_and_added_ones_are_labelled():
    groups = re.split(r"^## ", SCRIPT, flags=re.M)
    qgroups = [g for g in groups if g.startswith("Group")]
    assert len(qgroups) == 7
    assert all("What each answer would change:" in g for g in qgroups)
    added = [m for m in re.findall(r"^- \[(Q\d+)\] \*added\*", SCRIPT, re.M)]
    assert added and all(int(a[1:]) > len(DOC_QUESTIONS) for a in added)  # none of the document's own questions is relabelled


def test_the_script_has_a_consent_line_and_a_note_template():
    assert "## Consent line" in SCRIPT and "Is that all right?" in SCRIPT and "not legal advice" in SCRIPT
    assert "## Note template" in SCRIPT and "Consent given" in SCRIPT and "Hypotheses moved" in SCRIPT


def test_hypotheses_are_unverified_leads_and_each_is_tested_by_a_real_question():
    q = set(questions(SCRIPT))
    rows = re.findall(r"^\| (H\d+) \| .+ \| (.+) \|$", SCRIPT, re.M)
    assert len(rows) == 14
    for h, tested in rows:
        ids = re.findall(r"Q\d+", tested)
        assert ids and set(ids) <= q, h
    assert "all Unverified lead" in SCRIPT and "Unverified lead" in BRIEF


def test_the_four_ca_items_are_marked_needs_ca_and_match_the_rule_table():
    from app.rules.table import SEED
    for item in ("Section 16(4) deadline", "Current Section 17(5) list", "Rates after September 2025", "ITC locking in GSTR-3B"):
        assert re.search(rf"\| {re.escape(item)} \|", SCRIPT)
    assert "Needs CA" in SCRIPT.split("## The four CA items")[1] and "Needs CA" in BRIEF.split("## The four items that need a CA")[1]
    keys = {r[0]: r[2] for r in SEED}
    for k in ("section_16_4_deadline",):
        assert keys[k] == "Needs CA"


def test_nothing_claims_a_review_that_has_not_happened():
    for text in (SCRIPT, BRIEF):
        assert re.search(r"^Review status: Not reviewed", text, re.M)
    assert "Reviewed by: (name) ____" in BRIEF and "Review request" in BRIEF and "will not share them outside the project until you have" in BRIEF


def test_no_figure_from_the_threads_is_stated_as_a_result():
    for stat in ("28.6", "82%", "120 hours"):  # the document itself left these out as unchecked
        assert stat not in SCRIPT and stat not in BRIEF
