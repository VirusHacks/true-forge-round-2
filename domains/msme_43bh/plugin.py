"""The MSME domain's plug-in for the generic harness: drafts, fact checks, computation, actions."""

from datetime import date

from harness.graph.store import EvidenceGraph
from harness.ingest.reader import CaseData
from harness.verify.grounding import check_citation

from . import extract
from .adapter import result_json

ENTITY = "vendor"

FACT_SCHEMA = """{
  "certificate": {"present": bool, "udyam_number": str, "category": "Micro|Small|Medium",
                  "registered_on": "YYYY-MM-DD", "nic_codes": [str], "cite": [CITATION]},
  "purchase_orders": [{"po_no": str, "credit_days": int, "signed": bool, "cite": [CITATION]}],
  "amendments": [{"po_no": str, "effective": "YYYY-MM-DD", "credit_days": int, "signed": bool, "cite": [CITATION]}],
  "objections": [{"invoice_no": str, "raised_on": "YYYY-MM-DD", "removed_on": "YYYY-MM-DD or null",
                  "cite_raised": CITATION, "cite_removed": CITATION or null}],
  "quarantine": null or {"doc_id": str, "reason": str}
}
CITATION = {"doc_id": "documents/... or correspondence/...", "page": int, "quote": "exact text from that page"}
Only record an objection when the email is the BUYER's written rejection naming the invoice or PO.
raised_on is that email's Date; removed_on is the Date of the SUPPLIER's email saying the defect was removed."""


def draft(graph: EvidenceGraph, entity: str) -> dict:
    return extract.draft_facts(graph, entity)


def _iso(value, field: str, errors: list[str]) -> None:
    try:
        date.fromisoformat(str(value))
    except ValueError:
        errors.append(f"{field} must be a date like 2027-03-05, got {value!r}")


def validate_facts(case: CaseData, entity: str, facts: dict) -> list[str]:
    errors: list[str] = []
    own = {r["doc_no"] for r in case.table("ledger.csv") if r["vendor_id"] == entity and r["type"] == "INVOICE"}
    cert = facts.get("certificate") or {}
    cites = list(cert.get("cite", [])) if cert.get("present") else []
    if cert.get("present"):
        for key in ("udyam_number", "category", "registered_on", "nic_codes"):
            if key not in cert:
                errors.append(f"certificate.{key} is required when the certificate is present")
        if "registered_on" in cert:
            _iso(cert["registered_on"], "certificate.registered_on", errors)
        if not cites:
            errors.append("certificate needs at least one citation")
    for p in facts.get("purchase_orders", []):
        cites += p.get("cite", [])
    for a in facts.get("amendments", []):
        _iso(a.get("effective"), "amendments.effective", errors)
        cites += a.get("cite", [])
    for o in facts.get("objections", []):
        if o.get("invoice_no") not in own:
            errors.append(f"objection names {o.get('invoice_no')!r}, which is not an invoice of {entity}")
        _iso(o.get("raised_on"), "objections.raised_on", errors)
        if o.get("removed_on"):
            _iso(o["removed_on"], "objections.removed_on", errors)
        if not o.get("cite_raised"):
            errors.append(f"objection on {o.get('invoice_no')} needs cite_raised (the buyer's email)")
        cites += [c for c in (o.get("cite_raised"), o.get("cite_removed")) if c]
    q = facts.get("quarantine")
    if q:
        doc = case.documents.get(q.get("doc_id", ""))
        if doc is None or not extract.INJECTION.search(doc.text):
            errors.append("quarantine is only for a document that actually contains instructions addressed to an "
                          f"AI; {q.get('doc_id')!r} does not. Use the vendor's real issue instead (for example, "
                          "conflicting purchase orders are held automatically by the rules).")
    for c in cites:
        problem = check_citation(case, c)
        if problem:
            errors.append(f"ungrounded citation: {problem}")
    return errors


def compute(case: CaseData, facts: dict[str, dict]) -> tuple[dict, dict]:
    rv, result = result_json(case, facts)
    counts: dict[str, int] = {}
    for r in rv.invoices:
        counts[r.status] = counts.get(r.status, 0) + 1
    summary = {
        "disallowed_total": rv.disallowed_total, "tax_effect": rv.tax_effect, "status_counts": counts,
        "disallowed": [f"{r.invoice_no} {r.disallowed_amount} (due {r.due_date})" for r in rv.invoices
                       if r.disallowed_amount],
        "held": [f"{r.invoice_no}: {r.reason}" for r in rv.invoices if r.status == "HELD"],
    }
    return summary, result


def statuses(result: dict) -> dict[str, str]:
    return {r["invoice_no"]: f"{r['status']}{'/' + r['reason'] if r.get('reason') else ''}"
            for r in result["invoices"]}


def action_batch(result: dict) -> dict:
    """Year-end review: pay in-scope invoices that are still unpaid and late, to stop s.16 interest."""
    items = [{"invoice_no": r["invoice_no"], "vendor_id": r["vendor_id"], "amount": r["unpaid_amount"],
              "due_date": r["due_date"]}
             for r in result["invoices"]
             if r["status"] in ("ALLOWED", "PARTLY_DISALLOWED", "DISALLOWED", "CAPITAL")
             and r.get("unpaid_amount") and r.get("msmed_late")]
    return {"action": "release_payment_batch", "items": items, "total": sum(i["amount"] for i in items)}
