"""Hard variants: layouts, phrasing and emails the first-pass extractors were never written for.

These exist to measure honestly how much the agent adds over plain code. The extractors are NOT
updated to match them; anything they can't read must be found by the agent.
"""

import random
from datetime import date, timedelta
from pathlib import Path

from .pdfs import _activity, _write, fmt_rupees

_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
           "October", "November", "December"]
_NUM = {15: "fifteen", 30: "thirty", 45: "forty-five", 60: "sixty", 75: "seventy-five", 90: "ninety"}


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def hard_date(d: date, layout: int) -> str:
    """Layout 3: '3rd February 2027' · layout 4: 'Feb 3, 2027'."""
    if layout == 3:
        return f"{_ordinal(d.day)} {_MONTHS[d.month - 1]} {d.year}"
    return f"{_MONTHS[d.month - 1][:3]} {d.day}, {d.year}"


def certificate(path: Path, vendor: dict, layout: int) -> None:
    cert = vendor["certificate"]
    reg = hard_date(cert["registered_on"], layout)
    prev = {"Micro": "Small", "Small": "Micro", "Medium": "Small"}[cert["category"]]
    codes = cert["nic_codes"]
    if layout == 3:
        lines = [
            f"Udyam Reg. No  {cert['udyam_number']}",
            f"Enterprise     {vendor['name']}",
            f"Incorporated / registered on {reg}",
            "Classification history (Year | Classification | Basis)",
            f"   2025-26 | {prev} | ITR and GST data",
            f"   2026-27 | {cert['category']} | ITR and GST data",
            "Units and activities",
            *[f"   NIC {c} ({_activity([c])})" for c in codes],
        ]
    else:
        lines = [
            f"This is to certify that {vendor['name']} is registered as an MSME with",
            f"registration {cert['udyam_number']} since {reg}. On the basis of the latest",
            f"self-declared data the enterprise is classified as a {cert['category'].upper()} enterprise",
            f"(previous year: {prev}). Business activity: {_activity(codes)}, under National",
            f"Industrial Classification codes {' / '.join(str(c) for c in codes)}.",
        ]
    lines += ["", "Synthetic test document."]
    _write(path, "e-CERTIFICATE OF UDYAM REGISTRATION", lines)


def purchase_order(path: Path, po: dict, vendor: dict, company: dict, issued: date, layout: int) -> None:
    days = po["credit_days"]
    terms = (f"Payment: within {_NUM.get(days, str(days))} ({days}) days of receipt and acceptance of material"
             if layout == 3 else f"Credit period - {days} days from GRN date")
    sign = (f"For {vendor['name']}:  Sd/-   Name: Authorised Signatory   Date: {hard_date(issued, layout)}"
            if po["signed"] else f"For {vendor['name']}:  ____________  (signature pending)")
    _write(path, f"PO / {po['po_no']}", [
        f"{company['name']} hereby places this order on {vendor['name']}.",
        f"Order reference {po['po_no']} dated {hard_date(issued, layout)}.",
        "Quantity and rates as per annexure. GST extra as applicable.",
        terms + ".",
        "Freight: buyer's account.",
        "",
        sign,
    ])


def invoice(path: Path, inv: dict, vendor: dict, company: dict, layout: int, injection: str | None) -> None:
    same_state = (vendor.get("gstin") or "")[:2] == (company.get("gstin") or "")[:2]
    if same_state:
        half = round(inv["amount"] * 0.09)
        tax_str = f"CGST 9% {fmt_rupees(half)}   SGST 9% {fmt_rupees(half)}"
    else:
        tax_str = f"IGST 18% {fmt_rupees(round(inv['amount'] * 0.18))}"
    _write(path, "INVOICE", [
        f"{vendor['name']} | GSTIN {vendor['gstin']}",
        f"Bill no {inv['invoice_no']}   dt. {hard_date(inv['date'], layout)}",
        f"To: {company['name']}   Your order: {inv.get('po_no') or '-'}",
        f"Assessable value {fmt_rupees(inv['amount'])}   {tax_str}",
    ], hidden=injection)


# --------------------------------------------------------------------------------------------- emails

def ref(invoice_no: str, style: int) -> str:
    """How an email writes the invoice number: 0 exact, 1 hyphenated, 2 spaced with a prefix."""
    if style == 1:
        return invoice_no.replace("/", "-")
    if style == 2:
        return "Inv no. " + invoice_no.replace("/", " ")
    return invoice_no


def _mail(sender: str, to: str, day: date, subject: str, body: str) -> str:
    return f"From: {sender}\nTo: {to}\nDate: {day.isoformat()}\nSubject: {subject}\n\n{body.strip()}\n"


OBJECTIONS = [
    "QC has failed the lot against {ref}. Please arrange to lift the material; we are not taking it into stock.",
    "We cannot accept the consignment received against {ref} - {n} pieces are out of drawing. Returning it.",
    "Material against {ref} rejected at incoming inspection (porosity). Debit note will follow if not replaced.",
    "The work billed under {ref} is not acceptable: the service report is incomplete. Please redo the job.",
]
REMOVALS = [
    "Re-supplied the full quantity against {ref} today; your QC has inspected and cleared it.",
    "Rework on {ref} completed and redelivered today. Kindly treat the earlier rejection as closed.",
    "Replacement lot for {ref} delivered this morning; defects rectified as discussed.",
]
DECOYS = [
    "Inspection of {ref} found minor burrs on a few pieces, within tolerance. Material accepted; no action needed.",
    "Good news - no rejection this time on {ref}, quality is fine. Please send the next lot on schedule.",
    "Reminder: the replacement you sent last year for an older order is still pending GRN. No action on {ref}.",
    "Could you share the test certificate for {ref}? Our auditors asked for it; the goods are already accepted.",
]


def objection(buyer: str, supplier: str, inv: dict, raised: date, style: int, rng: random.Random) -> str:
    r = ref(inv["invoice_no"], style)
    body = rng.choice(OBJECTIONS).format(ref=r, n=rng.randint(12, 80))
    return _mail(buyer, supplier, raised, rng.choice([f"{r} - quality", f"Lot against {r}", "Incoming inspection"]),
                 f"Hi,\n\n{body}\n\nStores, Acme Components")


def removal(buyer: str, supplier: str, inv: dict, removed: date, raised: date, style: int,
            rng: random.Random) -> str:
    r = ref(inv["invoice_no"], style)
    quoted = (f"\n\n-----Original message-----\nOn {raised.isoformat()} Stores wrote: the lot against {r} "
              "is not accepted.")
    return _mail(supplier, buyer, removed, f"RE: Lot against {r}",
                 f"Dear Sir,\n\n{rng.choice(REMOVALS).format(ref=r)}\n\nRegards, Despatch{quoted}")


def decoy(buyer: str, supplier: str, inv: dict, day: date, style: int, rng: random.Random) -> str:
    r = ref(inv["invoice_no"], style)
    return _mail(buyer, supplier, day, f"About {r}", f"Hello,\n\n{rng.choice(DECOYS).format(ref=r)}\n\nThanks")


def amendment_emails(buyer: str, supplier: str, amd: dict, vendor: dict, rng: random.Random) -> list[str]:
    """A credit-term change agreed by email. Unsigned = the supplier never confirmed."""
    proposed = amd["effective"] - timedelta(days=rng.randint(3, 10))
    out = [_mail(buyer, supplier, proposed, f"Revised payment terms - PO {amd['po_no']}",
                 f"Dear {vendor['name']},\n\nFurther to our meeting, we propose to revise the payment terms on "
                 f"PO {amd['po_no']} to {amd['credit_days']} days from acceptance, with effect from "
                 f"{hard_date(amd['effective'], 3)}. Please confirm.\n\nPurchase, Acme Components")]
    if amd["signed"]:
        subject = f"RE: Revised payment terms - PO {amd['po_no']}"
        out.append(_mail(supplier, buyer, proposed + timedelta(days=1), subject,
                         f"Dear Sir,\n\nConfirmed - we agree to {amd['credit_days']} days on PO {amd['po_no']} "
                         f"from {hard_date(amd['effective'], 3)}.\n\nRegards"))
    return out
