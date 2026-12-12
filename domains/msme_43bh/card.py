"""Load a case card (YAML) into facts. The card is the ground truth a case is generated from."""

from pathlib import Path

import yaml

from .facts import (
    Amendment,
    Case,
    Certificate,
    CreditNote,
    Invoice,
    MasterRow,
    Objection,
    Payment,
    PurchaseOrder,
    Vendor,
)


def _vendor(v: dict) -> Vendor:
    c = v.get("certificate")
    cert = None if c is None else Certificate(
        udyam_number=c["udyam_number"], category=c["category"],
        registered_on=c["registered_on"], nic_codes=tuple(str(x) for x in c["nic_codes"]),
        gstin=c.get("gstin"))
    m = v.get("master", {})
    return Vendor(
        id=v["id"], name=v["name"], gstin=v["gstin"],
        master=MasterRow(m.get("msme_flag"), m.get("category"), m.get("udyam_number")),
        certificate=cert,
        pos=tuple(PurchaseOrder(p["po_no"], p["credit_days"], p["signed"])
                  for p in v.get("pos", [])),
        amendments=tuple(Amendment(a["po_no"], a["effective"], a["credit_days"], a["signed"])
                         for a in v.get("amendments", [])),
        quarantined=bool(v.get("quarantine", False)),
    )


def _invoice(i: dict) -> Invoice:
    o = i.get("objection")
    return Invoice(
        no=i["invoice_no"], vendor_id=i["vendor"], date=i["date"], amount=i["amount"],
        po_no=i.get("po_no"), received_on=i["received_on"],
        expense_type=i.get("expense_type", "REVENUE"),
        objection=None if o is None else Objection(o["raised_on"], o.get("removed_on")),
        footer_terms_days=i.get("footer_terms_days"),
    )


def load_card(path: str | Path) -> tuple[Case, dict]:
    """Return the case facts and the card's ``expected`` block (empty if none)."""
    data = yaml.safe_load(Path(path).read_text())
    case = Case(
        case_id=data["case_id"], tax_year_start=data["tax_year_start"], as_of=data["as_of"],
        tax_rate=str(data["tax_rate"]), mode=data.get("mode", "year_end_review"),
        vendors=tuple(_vendor(v) for v in data["vendors"]),
        invoices=tuple(_invoice(i) for i in data["invoices"]),
        payments=tuple(Payment(p["id"], p["vendor"], p["date"], p["amount"], p.get("reference"))
                       for p in data.get("payments", [])),
        credit_notes=tuple(CreditNote(c["id"], c["vendor"], c["date"], c["amount"], c["reference"])
                           for c in data.get("credit_notes", [])),
        cash_budget=data.get("cash_budget"),
    )
    return case, data.get("expected", {})
