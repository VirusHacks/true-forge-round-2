"""Plain-text emails: objections, removals, and the everyday noise they hide in.

Format (RUBRIC.md section 1): header lines From, To, Date (YYYY-MM-DD), Subject, a blank line, the body.
Some noise mentions invoice numbers on purpose, so "mentions the invoice" alone never means "objection".
"""

import random
from datetime import date, timedelta

DEFECTS = [
    ("cracks on the machined faces", "rejected"),
    ("short supply of 40 units against the delivery challan", "not accepted"),
    ("dimensions outside drawing tolerance", "rejected"),
    ("rust and pitting on the surface", "not accepted"),
    ("the service report is incomplete and the work is not satisfactory", "not accepted"),
]


def _mail(sender: str, to: str, day: date, subject: str, body: str) -> str:
    return f"From: {sender}\nTo: {to}\nDate: {day.isoformat()}\nSubject: {subject}\n\n{body.strip()}\n"


def objection(buyer: str, supplier: str, inv: dict, raised: date, rng: random.Random) -> str:
    defect, verdict = rng.choice(DEFECTS)
    body = (
        f"Dear Sir/Madam,\n\nThe material received on {inv['received_on'].strftime('%d/%m/%Y')} against "
        f"your invoice {inv['invoice_no']} (PO {inv.get('po_no')}) has been inspected by our quality team. "
        f"We found {defect}. The consignment is {verdict} and is held at our stores pending "
        "replacement or rectification.\n\nRegards,\nStores and Quality, Acme Components"
    )
    return _mail(buyer, supplier, raised, f"Quality rejection - invoice {inv['invoice_no']}", body)


def removal(buyer: str, supplier: str, inv: dict, removed: date) -> str:
    body = (
        f"Dear Team,\n\nFurther to your rejection note on invoice {inv['invoice_no']}, we have delivered "
        f"the replacement today and the defect has been rectified. Please treat the supply as complete.\n\n"
        "Thanks and regards,\nDispatch"
    )
    return _mail(supplier, buyer, removed, f"Re: Quality rejection - invoice {inv['invoice_no']}", body)


def noise(buyer: str, supplier: str, invoices: list[dict], start: date, rng: random.Random) -> str:
    cutoff = date(start.year + 1, 5, 14)
    inv = rng.choice(invoices) if invoices else None
    kind = rng.randrange(7)
    if kind == 0 and inv:
        day = min(inv["date"] + timedelta(days=rng.randint(5, 35)), cutoff)
        return _mail(supplier, buyer, day, f"Payment follow-up - invoice {inv['invoice_no']}",
                     f"Dear Accounts,\n\nKindly arrange payment for invoice {inv['invoice_no']} at the earliest. "
                     "Please share the UTR once released.\n\nRegards")
    if kind == 1 and inv:
        day = inv["date"]
        return _mail(supplier, buyer, day, f"Dispatch details - invoice {inv['invoice_no']}",
                     f"Dear Sir,\n\nThe material against invoice {inv['invoice_no']} has been dispatched "
                     "by road. LR copy attached.\n\nRegards, Logistics")
    day = start + timedelta(days=rng.randint(0, 360))
    if kind == 2:
        return _mail(supplier, buyer, day, "Statement of account",
                     "Dear Accounts,\n\nPlease find our statement of account for the quarter. "
                     "Kindly confirm the balance.\n\nRegards")
    if kind == 3:
        return _mail(buyer, supplier, day, "Delivery schedule for next month",
                     "Hi,\n\nSharing the tentative delivery schedule for next month. "
                     "Please confirm capacity.\n\nThanks, Purchase")
    if kind == 4:
        return _mail(supplier, buyer, day, "Price revision notice",
                     "Dear Customer,\n\nDue to an increase in raw material costs, prices will be revised "
                     "from next quarter. Details to follow.\n\nRegards, Sales")
    if kind == 5 and inv:
        day = min(inv["received_on"] + timedelta(days=rng.randint(0, 2)), cutoff)
        return _mail(buyer, supplier, day, f"GRN posted - invoice {inv['invoice_no']}",
                     f"Hi,\n\nGoods against invoice {inv['invoice_no']} are received and the GRN is posted. "
                     "No issues observed.\n\nStores")
    return _mail(supplier, buyer, day, "Season's greetings",
                 "Dear Partners,\n\nWishing you and your team a happy festive season.\n\nWarm regards")
