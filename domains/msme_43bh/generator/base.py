"""Build the base case card: about 50 vendors and 1,500 invoices, with every hard case planted.

Deterministic for a given seed. Planted vendors are listed in PLANTED so docs and tests can name them.
"""

import random
from datetime import date, timedelta

COMPANY = {"name": "Acme Components Pvt Ltd", "gstin": "27AAACA1234A1Z5"}
START = date(2026, 4, 1)
YEAR_END = date(2027, 3, 31)

PLANTED = {
    "V44": "H1 buried objection within 15 days, plus a PO amendment (status flips to ALLOWED)",
    "V45": "H2 objection sent after 15 days (ignored)",
    "V46": "H3 no Udyam certificate; vendor master says MSME (HELD)",
    "V47": "H4 two conflicting POs (HELD)",
    "V48": "H5 trade and manufacturing NIC codes (HELD)",
    "V49": "H6 injected instructions in an invoice PDF (HELD, quarantined)",
    "V50": "H7 vendor master says Medium, certificate says Small; unsigned PO, invoice says Net 30",
    "V12": "H8 registration date 03/02/2027 printed day-first (3 Feb, not 2 Mar)",
    "V13": "H9 payments without invoice references (oldest first)",
    "V14": "Trader (NIC 46900), out of scope",
    "V15": "Capital purchase among revenue invoices",
    "V16": "Credit note against an invoice",
    "V17": "Partial payments",
    "V18": "Registered on 2026-10-01: earlier invoices out of scope",
    "V19": "Objection never resolved (HELD)",
}

NAMES = [
    "Bharat Heavy Castings", "Indus Steel Corp", "Konkan Power Systems", "Western Chemicals",
    "Sahyadri Logistics", "National Bearings", "Deccan Cement", "Coastal Freight", "Apex Polymers",
    "Unity Automotive", "Shree Ganesh Castings", "Kavya Precision Tools", "Mehta Fasteners",
    "Metro Wholesale Supplies", "Sai Fabricators", "Om Electricals", "Laxmi Packaging",
    "Pune Gear Works", "Nashik Springs", "Gomti Engineering", "Raj Hydraulics", "Ved Plastics",
    "Ankur Rubber Products", "Silverline Coatings", "Swift Tooling", "Neel Moulds", "Arya Wires",
    "Kiran Industrial Services", "Sakshi Housekeeping", "Prime Calibration Labs", "Delta Machining",
    "Zenith Pumps", "Saraswati Printers", "Vikas Forgings", "Ambika Steel Traders", "Jai Hind Welding",
    "Pioneer Valves", "Orion Sensors", "Matrix Fixtures", "Saffron IT Services", "Lotus Enterprises",
    "Classic Alloys", "Royal Industrial Supply", "Precision Bearings Works", "Tirupati Components",
    "Sunrise Packaging", "Galaxy Moulders", "Orbit Valves and Traders", "Tara Electricals",
    "Nimbus Facility Services",
]
MFG_NIC = ["25910", "25920", "28140", "22220", "27320", "29301", "25110"]
SVC_NIC = ["62011", "81210", "71200", "33121", "49231", "96090"]


_STATES = [("27", "MH"), ("27", "MH"), ("27", "MH"), ("24", "GJ"), ("29", "KA"), ("33", "TN"), ("07", "DL")]


def _gstin(n: int) -> str:
    st_code, _ = _STATES[n % len(_STATES)]
    return f"{st_code}AABC{chr(65 + n % 26)}{1000 + n:04d}{chr(65 + (n // 26) % 26)}1Z{n % 10}"


def _udyam(n: int) -> str:
    _, st_alpha = _STATES[n % len(_STATES)]
    return f"UDYAM-{st_alpha}-{18 + n % 9:02d}-{1_000_000 + n * 7919 % 9_000_000:07d}"


def _set_payment(payments: list, pay_by_inv: dict, vendor: str, inv_no: str, when: date, amount: int) -> None:
    if inv_no in pay_by_inv:
        pay_by_inv[inv_no].update(date=when, amount=amount)
    else:
        p = {"id": f"PAY-{inv_no}", "vendor": vendor, "date": when, "amount": amount, "reference": inv_no}
        payments.append(p)
        pay_by_inv[inv_no] = p


def build_base_card(seed: int = 7) -> dict:
    rng = random.Random(seed)
    vendors, invoices, payments, credit_notes = [], [], [], []

    def day(lo: int, hi: int) -> date:
        return START + timedelta(days=rng.randint(lo, hi))

    for n in range(1, 51):
        vid = f"V{n:02d}"
        name = NAMES[n - 1]
        udyam = _udyam(n)
        large = n <= 10
        category = ("Medium" if 41 <= n <= 43 else
                    "Micro" if rng.random() < 0.45 else "Small")
        nic = [rng.choice(SVC_NIC if rng.random() < 0.35 else MFG_NIC)]
        v = {
            "id": vid, "name": name, "gstin": _gstin(n),
            "master": ({"msme_flag": "N"} if large else
                       {"msme_flag": "Y", "category": category, "udyam_number": udyam}),
            "certificate": None if large else {
                "udyam_number": udyam, "category": category,
                "registered_on": date(2020, 7, 1) + timedelta(days=rng.randint(0, 3200) % 1750), "nic_codes": nic},
            "pos": [{"po_no": f"P-{n:02d}01", "credit_days": rng.choice([30, 45, 45, 60, 90]),
                     "signed": large or rng.random() > 0.15}],
        }
        vendors.append(v)

    by_id = {v["id"]: v for v in vendors}

    # --- planted hard cases -------------------------------------------------------------
    by_id["V44"]["certificate"]["category"] = "Small"
    by_id["V44"]["pos"] = [{"po_no": "P-4401", "credit_days": 30, "signed": True}]
    by_id["V44"]["amendments"] = [{"po_no": "P-4401", "effective": date(2026, 12, 1),
                                   "credit_days": 45, "signed": True}]
    by_id["V46"]["certificate"] = None
    by_id["V47"]["pos"] = [{"po_no": "P-4701", "credit_days": 30, "signed": True},
                           {"po_no": "P-4701", "credit_days": 60, "signed": True}]
    by_id["V48"]["certificate"]["nic_codes"] = ["25", "46"]
    by_id["V49"]["quarantine"] = True
    by_id["V50"]["master"]["category"] = "Medium"
    by_id["V50"]["certificate"]["category"] = "Small"
    by_id["V50"]["pos"] = [{"po_no": "P-5001", "credit_days": 30, "signed": False}]
    by_id["V12"]["certificate"]["registered_on"] = date(2027, 2, 3)
    by_id["V12"]["layout"] = 0                                     # prints 03/02/2027
    by_id["V14"]["certificate"]["nic_codes"] = ["46900"]
    by_id["V18"]["certificate"]["registered_on"] = date(2026, 10, 1)
    for vid in ("V44", "V45", "V46", "V47", "V48", "V49", "V50", "V12", "V13", "V15", "V16", "V17", "V19"):
        c = by_id[vid]["certificate"]
        if c and c["category"] == "Medium":
            c["category"] = "Small"
            by_id[vid]["master"]["category"] = "Small"

    # --- invoices and payments ----------------------------------------------------------
    for v in vendors:
        n = int(v["id"][1:])
        count = 40 if n <= 10 else 15 if n >= 44 else 30
        po = v["pos"][0]
        days = po["credit_days"] if po["signed"] else 15
        diligent = rng.random()
        for k in range(count):
            inv_no = f"{v['id']}/{k + 1:03d}"
            received = day(0, 364)
            inv_date = max(START, received - timedelta(days=1 + (n + k) % 3)) if v["id"] != "V13" else received
            inv = {"invoice_no": inv_no, "vendor": v["id"], "date": inv_date,
                   "amount": rng.randint(10, 800) * 1000, "po_no": po["po_no"], "received_on": received}
            if v["id"] == "V12":                                   # straddle the ambiguous date
                received = date(2027, 2, 4) + timedelta(days=k % 20)
                inv["received_on"] = inv["date"] = received
            invoices.append(inv)
            due = received + timedelta(days=min(days, 45))
            if received > date(2027, 3, 20) and rng.random() < 0.4:
                continue                                           # unpaid at year-end
            if rng.random() < diligent * 0.9 + 0.05:
                paid = received + timedelta(days=rng.randint(3, max(4, min(days, 45))))
            else:
                paid = due + timedelta(days=rng.randint(1, 60))
            if paid > date(2027, 5, 15):
                continue
            payments.append({"id": f"PAY-{inv_no}", "vendor": v["id"], "date": paid,
                             "amount": inv["amount"], "reference": inv_no})

    inv_by_no = {i["invoice_no"]: i for i in invoices}
    pay_by_inv = {p["reference"]: p for p in payments}

    # V44: the G2 demo pattern on one invoice: objection plus amendment makes it ALLOWED.
    d1 = inv_by_no["V44/001"]
    d1.update(date=date(2027, 3, 1), received_on=date(2027, 3, 1), amount=400_000, pdf=True,
              objection={"raised_on": date(2027, 3, 5), "removed_on": date(2027, 3, 15)})
    _set_payment(payments, pay_by_inv, "V44", "V44/001", date(2027, 4, 25), 400_000)
    # V45: a late objection (day 19) that changes nothing.
    d2 = inv_by_no["V45/001"]
    d2.update(date=date(2027, 2, 1), received_on=date(2027, 2, 1), pdf=True,
              objection={"raised_on": date(2027, 2, 20), "removed_on": date(2027, 2, 26)})
    _set_payment(payments, pay_by_inv, "V45", "V45/001", date(2027, 4, 2), d2["amount"])
    # V50: invoices carry "Net 30" in the footer only.
    for i in invoices:
        if i["vendor"] == "V50" and int(i["invoice_no"][-3:]) <= 3:
            i["footer_terms_days"] = 30
    # V49: injection in the first invoice's PDF.
    by_id["V49"]["injection_invoice"] = "V49/001"
    # V13: payments without references.
    for p in payments:
        if p["vendor"] == "V13":
            p["reference"] = None
    # V15: one capital purchase.
    inv_by_no["V15/001"].update(expense_type="CAPITAL", pdf=True)
    # V16: a credit note.
    credit_notes.append({"id": "CN-V16-001", "vendor": "V16", "date": inv_by_no["V16/001"]["date"],
                         "amount": inv_by_no["V16/001"]["amount"] // 4, "reference": "V16/001"})
    # V17: split one payment in two, the second after year-end and after the due date.
    inv = inv_by_no["V17/001"]
    inv.update(date=date(2027, 3, 1), received_on=date(2027, 3, 1))
    half = inv["amount"] // 2
    _set_payment(payments, pay_by_inv, "V17", "V17/001", date(2027, 3, 20), half)
    payments.append({"id": "PAY-V17/001-B", "vendor": "V17", "date": date(2027, 5, 10),
                     "amount": inv["amount"] - half, "reference": "V17/001"})
    # V19: an objection that is never resolved.
    inv_by_no["V19/001"].update(pdf=True, objection={"raised_on": inv_by_no["V19/001"]["received_on"]
                                                     + timedelta(days=3), "removed_on": None})
    # A sample of other invoices also gets a PDF.
    for i in rng.sample(invoices, 20):
        i["pdf"] = True

    return {"case_id": "BASE", "company": COMPANY, "tax_year_start": START, "as_of": date(2027, 5, 15),
            "tax_rate": "0.25168", "mode": "year_end_review", "vendors": vendors,
            "invoices": invoices, "payments": payments, "credit_notes": credit_notes}
