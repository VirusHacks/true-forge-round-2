"""Turn the case's tables plus the recorded per-vendor facts into the rules engine's input, and
the engine's output into result.json with a citation for every invoice."""

from datetime import date

from harness.ingest.reader import CaseData

from . import extract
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


def build_case(case: CaseData, facts: dict[str, dict], held: set[str] = frozenset(),
               skip_entries: set[str] = frozenset()) -> Case:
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
    received = {r["invoice_no"]: _d(r["received_on"]) for r in case.table("grn.csv") if r["invoice_no"] not in held}
    objections = {o["invoice_no"]: o for f in facts.values() for o in f.get("objections", [])}
    ledger = [r for r in case.table("ledger.csv") if r["_row"] not in skip_entries
              and not (r["type"] == "INVOICE" and r["doc_no"] in held)
              and not (r["type"] != "INVOICE" and r["reference"] in held)]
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
                credit_notes=credit_notes, cash_budget=cfg.get("cash_budget"),
                bank_rate=str(cfg.get("bank_rate", "0.0625")))


def citations_for(case: CaseData, facts: dict[str, dict], vendor_id: str, invoice_no: str) -> list[dict]:
    """Where each figure for this invoice came from."""
    ledger_row = next(r["_row"] for r in case.table("ledger.csv") if r["doc_no"] == invoice_no)
    grn_row = next((r["_row"] for r in case.table("grn.csv") if r["invoice_no"] == invoice_no), None)
    cites = [{"doc_id": "ledger.csv", "row": ledger_row}]
    if grn_row:
        cites.append({"doc_id": "grn.csv", "row": grn_row})
    if any(r["vendor_id"] == vendor_id for r in case.table("vendor_master.csv")):
        cites.append({"doc_id": "vendor_master.csv", "row": vendor_id})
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
        qid = f["quarantine"]["doc_id"]
        qdoc = case.documents.get(qid)
        m = extract.INJECTION.search(qdoc.text) if qdoc else None
        page_no = 1
        quote = ""
        if qdoc:
            if m:
                quote = m.group(0).strip()
                page_no = next((i for i, p in enumerate(qdoc.pages, 1) if quote.lower() in p.lower()), 1)
            elif qdoc.pages and qdoc.pages[0].strip():
                quote = qdoc.pages[0].strip().splitlines()[0][:80]
        cites.append({"doc_id": qid, "page": page_no, "quote": quote})
    return cites


def result_json(case: CaseData, facts: dict[str, dict], anomalies: dict | None = None) -> tuple[Review, dict]:
    """Rules over the clean rows; invoices with data problems come back as HELD with the reason."""
    anomalies = anomalies or {"holds": {}, "skip_entries": set(), "warnings": []}
    holds = anomalies["holds"]
    rv = review(build_case(case, facts, set(holds), anomalies["skip_entries"]))
    out = rv.to_dict()
    vendor_of = {r["doc_no"]: r["vendor_id"] for r in case.table("ledger.csv") if r["type"] == "INVOICE"}
    amount_of = {r["doc_no"]: r["amount"] for r in case.table("ledger.csv") if r["type"] == "INVOICE"}
    for inv, reason in sorted(holds.items()):
        if inv not in vendor_of:           # a receipt for an invoice the ledger doesn't have: warning only
            continue
        amount = int(amount_of[inv]) if str(amount_of.get(inv, "")).isdigit() else 0
        out["invoices"].append({"invoice_no": inv, "vendor_id": vendor_of.get(inv, ""), "amount": amount,
                                "status": "HELD", "reason": reason, "acceptance_date": None, "credit_days": None,
                                "due_date": None, "allowed_amount": 0, "disallowed_amount": 0, "msmed_late": None,
                                "unpaid_amount": 0, "s16_interest": 0})
    out["warnings"] = list(out.get("warnings", [])) + list(anomalies["warnings"])
    for inv in out["invoices"]:
        inv["citations"] = citations_for(case, facts, inv["vendor_id"], inv["invoice_no"])
    return rv, out
