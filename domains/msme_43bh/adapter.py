"""Turn the case's tables plus the recorded per-vendor facts into the rules engine's input, and
the engine's output into result.json with a citation for every invoice."""

from datetime import date

from harness.ingest.reader import CaseData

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
from .rules import Review, review


def _d(s: str | None) -> date | None:
    return date.fromisoformat(s) if s else None


def build_case(case: CaseData, facts: dict[str, dict]) -> Case:
    vendors = []
    for row in case.table("vendor_master.csv"):
        f = facts.get(row["vendor_id"], {})
        c = f.get("certificate") or {}
        complete = c.get("present") and all(k in c for k in ("udyam_number", "category", "registered_on", "nic_codes"))
        cert = Certificate(c["udyam_number"], c["category"], _d(c["registered_on"]),
                           tuple(c.get("nic_codes", ())), c.get("gstin")) if complete else None
        vendors.append(Vendor(
            id=row["vendor_id"], name=row["vendor_name"], gstin=row["gstin"],
            master=MasterRow(row["msme_flag"] or None, row["msme_category"] or None, row["udyam_number"] or None),
            certificate=cert,
            pos=tuple(PurchaseOrder(p["po_no"], int(p["credit_days"]), bool(p["signed"]))
                      for p in f.get("purchase_orders", [])),
            amendments=tuple(Amendment(a["po_no"], _d(a["effective"]), int(a["credit_days"]), bool(a["signed"]))
                             for a in f.get("amendments", [])),
            quarantined=bool(f.get("quarantine")),
        ))
    received = {r["invoice_no"]: _d(r["received_on"]) for r in case.table("grn.csv")}
    objections = {o["invoice_no"]: o for f in facts.values() for o in f.get("objections", [])}
    ledger = case.table("ledger.csv")
    invoices = []
    for r in ledger:
        if r["type"] != "INVOICE":
            continue
        o = objections.get(r["doc_no"])
        invoices.append(Invoice(
            no=r["doc_no"], vendor_id=r["vendor_id"], date=_d(r["date"]), amount=int(r["amount"]),
            po_no=r["po_no"] or None, received_on=received[r["doc_no"]],
            expense_type=r["expense_type"] or "REVENUE",
            objection=Objection(_d(o["raised_on"]), _d(o.get("removed_on"))) if o else None))
    payments = tuple(Payment(r["doc_no"], r["vendor_id"], _d(r["date"]), int(r["amount"]), r["reference"] or None)
                     for r in ledger if r["type"] == "PAYMENT")
    credit_notes = tuple(CreditNote(r["doc_no"], r["vendor_id"], _d(r["date"]), int(r["amount"]), r["reference"])
                         for r in ledger if r["type"] == "CREDIT_NOTE")
    cfg = case.config
    return Case(case_id=cfg["case_id"], tax_year_start=_d(str(cfg["tax_year"]["start"])),
                as_of=_d(str(cfg["as_of"])), tax_rate=str(cfg["tax_rate"]), mode=cfg["mode"],
                vendors=tuple(vendors), invoices=tuple(invoices), payments=payments,
                credit_notes=credit_notes, cash_budget=cfg.get("cash_budget"))


def citations_for(case: CaseData, facts: dict[str, dict], vendor_id: str, invoice_no: str) -> list[dict]:
    """Where each figure for this invoice came from."""
    ledger_row = next(r["_row"] for r in case.table("ledger.csv") if r["doc_no"] == invoice_no)
    grn_row = next(r["_row"] for r in case.table("grn.csv") if r["invoice_no"] == invoice_no)
    cites = [{"doc_id": "ledger.csv", "row": ledger_row}, {"doc_id": "grn.csv", "row": grn_row},
             {"doc_id": "vendor_master.csv", "row": vendor_id}]
    cites += [{"doc_id": "ledger.csv", "row": r["_row"]} for r in case.table("ledger.csv")
              if r["reference"] == invoice_no]
    f = facts.get(vendor_id, {})
    for c in (f.get("certificate") or {}).get("cite", []):
        cites.append(c)
    for p in f.get("purchase_orders", []) + f.get("amendments", []):
        cites += p.get("cite", [])
    for o in f.get("objections", []):
        if o["invoice_no"] == invoice_no:
            cites += [c for c in (o.get("cite_raised"), o.get("cite_removed")) if c]
    if f.get("quarantine"):
        cites.append({"doc_id": f["quarantine"]["doc_id"], "page": 1, "quote": "(quarantined: injected instructions)"})
    return cites


def result_json(case: CaseData, facts: dict[str, dict]) -> tuple[Review, dict]:
    rv = review(build_case(case, facts))
    out = rv.to_dict()
    for inv in out["invoices"]:
        inv["citations"] = citations_for(case, facts, inv["vendor_id"], inv["invoice_no"])
    return rv, out
