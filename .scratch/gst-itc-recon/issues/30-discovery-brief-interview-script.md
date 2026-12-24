# 30: Discovery brief and interview script

**What to build:** A discovery brief and an interview script written from the source document and the Reddit threads, ready for use with a real practitioner.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [x] Every open question in the source document appears in the script (checklist)
- [x] Questions are grouped by what each answer would change, with a note template and a consent line
- [x] Hypotheses are marked Unverified lead and the four CA items Needs CA
- [ ] A CA or accounts practitioner is asked to review before it is shared

**Spec:** see docs/specs/README.md for the piece this belongs to.


## Built (notes)

- `backend/discovery/brief.md` and `backend/discovery/interview-script.md` (they live under `backend/` so the checks run in the same test image, as the open-items register does). `backend/tests/test_discovery.py` checks them.
- Script: the research document's 15 interview questions plus its "checks on this document" question, in its own words with ids Q01 to Q16, in the document's groups (size and cost, causes, data and process, eligibility and notices, tools and trust, checks), each group saying what an answer would change; six questions added by the build are labelled *added* (Q17 to Q22: 17(5) list and rates, e-way and notice-reply values, legitimate early supplier view, chasing, expected evidence, Hindi templates). Consent line, one-page note template, 14 hypotheses H01 to H14 each marked Unverified lead and mapped to the questions that test it, the four CA items marked Needs CA.
- Brief: problem, people, the day 1 to 20 cycle, what is measured (none claimed), the shape the project took, the two-week plan with a real partner, and a review request to send to a CA.
- Test: every document question is present verbatim; added ones are labelled and none relabels a document question; hypotheses map to real question ids; the four CA items are present and the rule table's Section 16(4) row is Needs CA; the unchecked statistics the document left out are absent; nothing claims a review.

## Not met

- [ ] A CA or accounts practitioner is asked to review before it is shared. The request text is written, but nobody has been asked and nobody has reviewed. Both files say "Review status: Not reviewed" and must not be shared outside the project until the owner changes that after a real review. Left unticked on purpose.
