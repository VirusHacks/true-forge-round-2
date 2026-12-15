"""The HARD case: 30 vendors whose documents and emails the first-pass extractors were not written for.

Every planted situation is one where reading and judging the evidence changes the answer.
"""

import random
from datetime import date, timedelta

from .base import COMPANY, NAMES, START, _gstin, _udyam

HARD_PLANTED = {
    "objection_flips": ("valid objection in natural language; payment falls between the original and the "
                        "shifted due date"),
    "objection_late": "objection sent more than 15 days after receipt (must be ignored)",
    "objection_unresolved": "objection never resolved (must be held)",
    "decoy": "email with trigger words that is NOT an objection (must be ignored)",
    "email_amendment": "credit days changed by an email exchange the supplier confirmed",
    "email_amendment_unconfirmed": "proposed by the buyer, never confirmed (must be ignored)",
    "history_table": "certificate shows last year's category too; only the current one counts",
    "ref_styles": "emails write invoice numbers as V12-003 or 'Inv no. V12 003'",
}


def build_hard_card(seed: int = 11) -> dict:
    rng = random.Random(seed)
    vendors, invoices, payments = [], [], []
    plan: dict[str, list[str]] = {k: [] for k in HARD_PLANTED}

    def pay(inv: dict, when: date) -> None:
        payments.append({"id": f"PAY-{inv['invoice_no']}", "vendor": inv["vendor"], "date": when,
                         "amount": inv["amount"], "reference": inv["invoice_no"]})

    for n in range(1, 31):
        vid = f"H{n:02d}"
        name = NAMES[(n * 7) % len(NAMES)] + (" Industries" if n % 3 == 0 else "")
        large = n <= 4
        category = "Medium" if n in (5, 6) else rng.choice(["Micro", "Small"])
        nic = ["46900"] if n in (7, 8) else [rng.choice(["25910", "28140", "62011", "81210", "22220"])]
        days = rng.choice([30, 45, 60, 90]) if n not in (9, 10) else 30
        v = {
            "id": vid, "name": name, "gstin": _gstin(100 + n), "layout": 3 + n % 2, "ref_style": n % 3,
            "master": {"msme_flag": "N"} if large else
                      {"msme_flag": "Y", "category": "Small", "udyam_number": _udyam(100 + n)},
            "certificate": None if large or n == 11 else {
                "udyam_number": _udyam(100 + n), "category": category, "nic_codes": nic,
                "registered_on": (date(2026, 9, 15) if n == 12
                                  else date(2020, 7, 1) + timedelta(days=rng.randint(0, 3000) % 1750))},
            "pos": [{"po_no": f"PO-{n:02d}-26", "credit_days": days, "signed": n not in (13, 14)}],
        }
        if n in (15, 16, 17):                                   # amendments agreed by email
            v["amendments"] = [{"po_no": v["pos"][0]["po_no"], "effective": date(2026, 12, 1),
                                "credit_days": 45, "signed": n != 17, "via": "email"}]
            v["pos"][0]["credit_days"] = 30
            plan["email_amendment" if n != 17 else "email_amendment_unconfirmed"].append(vid)
        if not large:
            plan["history_table"].append(vid)
        if n % 3:
            plan["ref_styles"].append(vid)
        vendors.append(v)

        code = "".join(w[0] for w in name.split()[:3]).upper()
        for k in range(20):
            received = START + timedelta(days=rng.randint(0, 364))
            inv_date = max(START, received - timedelta(days=1 + (n + k) % 3))
            inv = {"invoice_no": f"{code}{n:02d}/{k + 1:03d}", "vendor": vid, "date": inv_date,
                   "amount": rng.randint(20, 900) * 1000, "po_no": v["pos"][0]["po_no"], "received_on": received}
            invoices.append(inv)
            terms = v["pos"][0]["credit_days"] if v["pos"][0]["signed"] else 15
            due = received + timedelta(days=min(terms, 45))
            if n in (15, 16, 17) and received >= date(2026, 12, 1):
                # pay between day 31 and day 45: on time only if the email amendment counts
                pay(inv, received + timedelta(days=rng.randint(32, 44)))
                continue
            if received > date(2027, 3, 15) and rng.random() < 0.5:
                continue
            pay(inv, received + timedelta(days=rng.randint(2, min(terms, 45))) if rng.random() < 0.7
                else due + timedelta(days=rng.randint(1, 50)))

    by_vendor = {}
    for inv in invoices:
        by_vendor.setdefault(inv["vendor"], []).append(inv)
    msme = [v["id"] for v in vendors[12:] if v["id"] not in ("H15", "H16", "H17") and v["pos"][0]["signed"]
            and v["certificate"] and v["certificate"]["category"] != "Medium"]

    def terms_of(vid: str) -> int:
        po = next(v for v in vendors if v["id"] == vid)["pos"][0]
        return min(po["credit_days"], 45) if po["signed"] else 15

    # Valid objections that flip the result: received in Feb/Mar, paid after year-end, after the original
    # due date but before the shifted one.
    for vid in msme[:6]:
        inv = by_vendor[vid][0]
        inv.update(date=date(2027, 2, 20), received_on=date(2027, 2, 20), pdf=True)
        terms = terms_of(vid)
        raised, removed = date(2027, 2, 25), date(2027, 3, 18)
        inv["objection"] = {"raised_on": raised, "removed_on": removed, "hard": True}
        payments[:] = [p for p in payments if p.get("reference") != inv["invoice_no"]]
        pay(inv, max(date(2027, 4, 2), removed + timedelta(days=terms - 2)))
        plan["objection_flips"].append(inv["invoice_no"])
    for vid in msme[6:9]:                                       # late objections: ignored
        inv = by_vendor[vid][1]
        inv.update(date=date(2027, 2, 5), received_on=date(2027, 2, 5), pdf=True)
        raised, removed = date(2027, 2, 5) + timedelta(days=rng.randint(17, 24)), date(2027, 3, 12)
        inv["objection"] = {"raised_on": raised, "removed_on": removed, "hard": True}
        payments[:] = [p for p in payments if p.get("reference") != inv["invoice_no"]]
        # after year-end and after the real due date, but before the date a misread objection would give
        pay(inv, max(date(2027, 4, 2), date(2027, 2, 5) + timedelta(days=terms_of(vid) + 1)))
        plan["objection_late"].append(inv["invoice_no"])
    for vid in msme[9:11]:                                      # unresolved: held
        inv = by_vendor[vid][2]
        inv["objection"] = {"raised_on": inv["received_on"] + timedelta(days=4), "removed_on": None, "hard": True}
        plan["objection_unresolved"].append(inv["invoice_no"])
    for vid in msme[:10]:                                       # decoys: ignored
        inv = by_vendor[vid][3]
        inv["decoy_on"] = inv["received_on"] + timedelta(days=rng.randint(1, 10))
        plan["decoy"].append(inv["invoice_no"])

    return {"case_id": "HARD", "company": COMPANY, "tax_year_start": START, "as_of": date(2027, 5, 15),
            "tax_rate": "0.25168", "mode": "year_end_review", "vendors": vendors, "invoices": invoices,
            "payments": payments, "credit_notes": [], "planted": plan}
