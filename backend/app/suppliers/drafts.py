"""Chase messages: a template that states only the facts, an optional small-model rewrite of the tone, and a check that decides whether a draft may be approved. Pure apart from the model call."""
import re

from ..explain.second import numbers_supported
from ..slots import llm

ASKS = {  # ask type -> (token every draft must contain, English phrase, Hindi phrase)
    "file_gstr1": ("GSTR-1", "these are not yet in our GSTR-2B for {period}, please check that they are included in your GSTR-1, or file it if it is still pending", "ये चालान अभी {period} के हमारे GSTR-2B में नहीं हैं, कृपया जाँचें कि ये आपके GSTR-1 में शामिल हैं, या दाखिल करना बाकी हो तो दाखिल करें"),
    "add_invoice": ("missing from", "these are missing from our GSTR-2B for {period} although your other invoices are there, please add them in your next return", "आपके अन्य चालान हमारे GSTR-2B में हैं लेकिन {period} के ये चालान नहीं हैं (missing from GSTR-2B), कृपया इन्हें अपने अगले रिटर्न में जोड़ें"),
    "use_iff": ("IFF", "please report these invoices through the monthly facility (IFF) or file early so they appear in our GSTR-2B", "कृपया इन चालानों को मासिक सुविधा (IFF) से रिपोर्ट करें या जल्दी दाखिल करें ताकि ये हमारे GSTR-2B में दिखाई दें"),
    "issue_irn": ("IRN", "please issue an IRN (e-invoice) for these invoices", "कृपया इन चालानों के लिए IRN (ई-इनवॉइस) जारी करें"),
    "fix_gstin": ("GSTIN", "the GSTIN on these invoices does not look right, please confirm the correct GSTIN", "इन चालानों पर GSTIN सही नहीं लग रहा है, कृपया सही GSTIN की पुष्टि करें"),
}
TOKENS = tuple(v[0] for v in ASKS.values())
HEAD = {"en": "Dear {name},", "hi": "प्रिय {name},"}
INTRO = {"en": {"polite": "We hope you are well. Regarding the invoices below,", "firm": "Regarding the invoices below,"},
         "hi": {"polite": "आशा है आप स्वस्थ होंगे। नीचे दिए गए चालानों के बारे में,", "firm": "नीचे दिए गए चालानों के बारे में,"}}
CLOSE = {"en": {"polite": "Thank you for your help.", "firm": "Please let us know once this is done."}, "hi": {"polite": "आपके सहयोग के लिए धन्यवाद।", "firm": "कृपया यह हो जाने पर हमें बताएं।"}}
LINE = {"en": "Invoice {no}, tax amount {tax}", "hi": "चालान {no}, कर राशि {tax}"}
FORBIDDEN = ["default", "defaulted", "defaulter", "evade", "evasion", "fraud", "cheat", "illegal", "penalt", "liable", "cancelled", "धोखा", "चोरी", "अपराध", "रद्द", "जुर्माना"]
MAX_LINES = 30


class NothingToSend(Exception):
    pass


def facts(item: dict, period: str) -> str:
    return "\n".join([period, *(f"{i['invoice_no']} {i['tax']}" for i in item["invoices"][:MAX_LINES])])


def template(item: dict, period: str, language: str, tone: str, sender: str) -> str:
    if item["ask_type"] not in ASKS:
        raise NothingToSend("This is a question for your CA, not a message for the supplier")
    tok, en, hi = ASKS[item["ask_type"]]
    phrase = (en if language == "en" else hi).format(period=period)
    lines = [LINE[language].format(no=i["invoice_no"], tax=i["tax"]) for i in item["invoices"][:MAX_LINES]]
    more = len(item["invoices"]) - MAX_LINES
    if more > 0:
        lines.append(f"(+{more})" if language == "en" else f"(+{more} और)")
    return "\n".join([HEAD[language].format(name=item["supplier_name"]), "", f"{INTRO[language][tone]} {phrase}.", "", *lines, "", CLOSE[language][tone], sender])


def rewrite(conn, tenant_id: int, text: str, language: str, tone: str):
    """Asks the small model to change only the tone. Returns (text, model_version) or (None, why)."""
    prompt = (f"Rewrite this message to a supplier in a {tone} tone, in {'English' if language == 'en' else 'Hindi'}. Keep every invoice number, amount, date and the request exactly. "
              "Do not add facts, dates, deadlines, threats or any claim about what the supplier did or failed to do. Answer with the message only.\n\n" + text)
    try:
        out = llm.complete(conn, tenant_id, "small", [{"role": "user", "content": prompt}], "chase_draft", 700)
    except llm.SlotUnavailable:
        return None, "No small model is enabled, so the plain template is used"
    except Exception as e:
        return None, f"The small model call failed ({str(e)[:80]}), so the plain template is used"
    return out["text"].strip(), out["model_version"]


def check(body: str, item: dict, period: str, language: str, status_verified_cancelled: bool = False) -> list[str]:
    """Problems that stop approval: an empty draft, a missing or invented invoice, a wrong or missing ask, an accusation, the wrong language."""
    if not body.strip():
        return ["empty"]
    problems = [f"missing_invoice:{i['invoice_no']}" for i in item["invoices"][:MAX_LINES] if i["invoice_no"] not in body]
    tok = ASKS.get(item["ask_type"], ("",))[0]
    if not tok or tok not in body:
        problems.append(f"missing_ask:{item['ask_type']}")
    problems += [f"wrong_ask:{t}" for t in TOKENS if t != tok and t in body]
    if not numbers_supported(body.replace("₹", " "), {facts(item, period): ""}, item["supplier_name"] + " " + period):
        problems.append("number_not_in_the_facts")
    low = body.lower()
    for w in FORBIDDEN:
        if w in ("cancelled", "रद्द") and status_verified_cancelled:
            continue
        if w in low:
            problems.append(f"accusation:{w}")
    dev = len(re.findall(r"[ऀ-ॿ]", body))
    if language == "hi" and dev < 20:
        problems.append("not_hindi")
    if language == "en" and dev > 0:
        problems.append("not_english")
    return problems
