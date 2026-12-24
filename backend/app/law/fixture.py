"""A made-up statute and question set for testing retrieval. FIXTURE ONLY: the "Widget Levy Act" does not exist, its provisions say nothing about
real GST law, and nothing here may be cited as law. The section numbers imitate real ones (16(4), 17(5)) only to test exact-number matching.
"""
from datetime import date

# (ref, title, original text, amended text or None)
PROVISIONS = [
    ("3", "Registration of widget makers", "Every widget maker whose yearly output passes four hundred crates must register with the Widget Board within thirty days.", "Every widget maker whose yearly output passes six hundred crates must register with the Widget Board within twenty days."),
    ("5(2)", "Gadget ledger", "A gadget ledger must be kept at the place of making and must record each gadget lot by serial number.", None),
    ("7", "Sprocket import tag", "Imported sprockets must carry a blue import tag showing the harbour of entry and the date of landing.", None),
    ("9(4)", "Flange levy rate", "The flange levy is charged at nine parts in a hundred of the flange sale price, payable when the flange leaves the works.", "The flange levy is charged at eleven parts in a hundred of the flange sale price, payable when the flange is invoiced."),
    ("12", "Cog rebate", "A maker who exports cogs may claim a cog rebate equal to the levy paid on the cog materials.", None),
    ("14", "Gear dispatch notice", "A gear dispatch notice must be sent to the Board before gears are moved between two works of one maker.", None),
    ("16(4)", "Valve return window", "A valve return must be filed within seven days after the end of the valve month, and a late valve return pays a fixed late fee per day.", "A valve return must be filed within ten days after the end of the valve month, and a late valve return pays a fixed late fee per day."),
    ("17(5)", "Barred bolt credit", "Credit for bolts bought for staff recreation, for club dues and for private carriages is barred and cannot be set off against levy.", "Credit for bolts bought for staff recreation, club dues, private carriages and holiday travel is barred and cannot be set off against levy."),
    ("19", "Rivet refund", "A rivet refund is paid when rivets are scrapped under supervision and the scrap certificate is produced to the Board.", None),
    ("21", "Washer audit", "The Board may order a washer audit of any maker once in a washer year, with fifteen days written notice.", None),
    ("23", "Nut penalty", "A maker who sells loose nuts without the nut seal pays a penalty of one tenth of the nut value, with a floor amount.", None),
    ("25(1)", "Spindle appeal", "An appeal against a spindle order lies to the Appeal Panel within sixty days of the order.", "An appeal against a spindle order lies to the Appeal Panel within forty five days of the order."),
    ("27", "Cam exemption", "Cams made for school workshops are exempt from the levy if the school gives a written cam declaration.", None),
    ("29", "Lathe composition", "A small lathe shop may choose the lathe composition scheme and pay a flat share of turnover each quarter.", None),
    ("31(3)", "Shaft threshold", "The shaft threshold for compulsory shaft returns is set by the Board by notice and published on the Board noticeboard.", None),
    ("33", "Bearing tag", "Every bearing sold in a sealed box must show the bearing tag number and the name of the maker on the box.", None),
    ("35", "Pulley invoicing", "A pulley invoice must show the pulley count, the unit price, the levy rate and the buyer's widget number.", "A pulley invoice must show the pulley count, the unit price, the levy rate, the buyer's widget number and the date of pulley delivery."),
    ("37(2)", "Chain deposit", "A chain dealer must keep a chain deposit with the Board that is no less than one month of expected chain levy.", None),
    ("39", "Clutch fee", "A clutch fee is due from any maker who asks for a clutch ruling, payable before the ruling is given.", None),
    ("41(1)", "Piston credit", "A maker may set off piston credit against flange levy once the pistons have been received and entered in the gadget ledger.", "A maker may set off piston credit against flange levy once the pistons have been received, paid for and entered in the gadget ledger."),
    ("43", "Axle records", "Axle records must be kept for six axle years and shown to the Board on request.", None),
    ("45", "Hinge mistakes", "A hinge mistake in a return may be corrected by a hinge amendment filed before the next return falls due.", None),
    ("47(3)", "Latch interest", "Latch interest runs on any levy not paid by its due date from the day after the due date until the day of payment.", None),
    ("49", "Gasket seizure", "The Board may seize gaskets that move without a gasket permit and hold them until the permit is shown.", None),
    ("51", "Coupling outsourced work", "Work sent to another works for coupling is covered by a coupling challan that names the maker, the works and the lots.", None),
    ("53(1)", "Crank agents", "A crank agent who collects levy for a maker must register as a crank agent and pass the levy on within three days.", None),
    ("55", "Manifold online filing", "Manifold returns are filed online on the Board portal with the maker's key, and a paper manifold return is not accepted.", None),
    ("57", "Lever advance ruling", "A maker may ask the Board for a lever advance ruling before starting a new lever line.", None),
    ("59(4)", "Socket disputes", "Socket disputes between makers are settled by a socket mediator named by the Board within ninety days.", None),
    ("61", "Turbine special zones", "Turbines made inside a turbine zone are supplied to makers outside the zone with levy on the full turbine value.", None),
]
ORIGINAL = (date(2020, 1, 1), date(2023, 3, 31))
AMENDED = (date(2023, 4, 1), None)


def documents() -> list[dict]:
    def text(i):
        return "\n\n".join(f"Section {r}. {t}\n\n{body[i]}" for r, t, *body in [(p[0], p[1], p[2], p[3] or p[2]) for p in PROVISIONS])
    return [
        {"key": "A", "url": "fixture://widget-levy-act/original", "title": "Widget Levy Act, original text (FIXTURE, not law)", "text": text(0), "from": ORIGINAL[0], "to": ORIGINAL[1]},
        {"key": "B", "url": "fixture://widget-levy-act/amended", "title": "Widget Levy Act, as amended (FIXTURE, not law)", "text": text(1), "from": AMENDED[0], "to": AMENDED[1]},
    ]


NOW, THEN = date(2024, 6, 1), date(2022, 6, 1)
# (category, as_of, question, section ref). Gold is the chunk with that ref in the document in force on the date.
QUESTIONS = [
    ("en", NOW, "How many crates of yearly output make a widget maker register with the Widget Board?", "3"),
    ("en", NOW, "What percentage of the flange sale price is the flange levy and when is it payable?", "9(4)"),
    ("en", NOW, "Which bolt purchases are barred from credit against the levy?", "17(5)"),
    ("en", NOW, "Within how many days must an appeal against a spindle order go to the Appeal Panel?", "25(1)"),
    ("en", NOW, "What must a pulley invoice show?", "35"),
    ("en", NOW, "When can a piston credit be set off against the flange levy?", "41(1)"),
    ("en", NOW, "Who settles socket disputes between makers and how fast?", "59(4)"),
    ("en", NOW, "Can a paper manifold return be filed?", "55"),
    ("hi-en", NOW, "widget maker ko Widget Board mein kitne crates ke baad register karna padta hai", "3"),
    ("hi-en", NOW, "flange levy ki rate kitni hai aur kab dena hota hai", "9(4)"),
    ("hi-en", NOW, "bolt credit kin cheezon par allowed nahi hai, club dues aur private carriages ka kya", "17(5)"),
    ("hi-en", NOW, "spindle order ke against appeal kitne din mein Appeal Panel ke paas jaana hai", "25(1)"),
    ("hi-en", NOW, "valve return kitne din ke andar file karna hai aur late fee kya hai", "16(4)"),
    ("hi-en", NOW, "piston credit ko flange levy se kab set off kar sakte hain", "41(1)"),
    ("hi-en", NOW, "gasket permit ke bina gaskets move ho jaye to Board kya karta hai", "49"),
    ("hi-en", NOW, "crank agent ko levy Board ko kitne din mein pass karni hoti hai", "53(1)"),
    ("section", NOW, "Section 9(4)", "9(4)"),
    ("section", NOW, "section 16 (4) valve", "16(4)"),
    ("section", NOW, "what does Section 17(5) say", "17(5)"),
    ("section", NOW, "Section 25(1) spindle", "25(1)"),
    ("section", NOW, "Section 41(1)", "41(1)"),
    ("section", NOW, "Section 3 registration", "3"),
    ("section", THEN, "Section 16(4)", "16(4)"),
    ("section", THEN, "Section 9(4) flange", "9(4)"),
]
