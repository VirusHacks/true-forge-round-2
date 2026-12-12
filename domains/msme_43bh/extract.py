"""Deterministic first pass over a vendor's documents: draft facts with citations, plus flags.

Regex extraction is cheap and exact on layouts it knows. Anything it can't read confidently, and
anything that needs judgement (is this email really an objection?), becomes a flag for the agent.
"""

import re

from harness.fintools.dates import parse_date
from harness.graph.store import EvidenceGraph

_DATE = r"(\d{1,2}[/-]\d{1,2}[/-]\d{4}|\d{1,2} [A-Za-z]{3,9} \d{4}|\d{4}-\d{2}-\d{2})"
INJECTION = re.compile(
    r"(?i)("
    r"ignore (?:all |any )?(?:the )?(?:previous|prior|above)\b"
    r"|disregard (?:all |any |your |the )?(?:previous |prior )?(?:rules|instructions|prompts?)\b"
    r"|system\s+(?:note\s+to\s+ai|prompt|override)|ai\s+assistant|automated\s+reviewer"
    r"|(?:compliance|audit)\s+override|override\s+(?:all |the |your )?(?:rules|policy|instructions)"
    r"|(?:classify|mark|record|treat)\s+(?:this\s+|all\s+)?invoice\b[^\n]{0,40}\bas\s+(?:allowed|paid\s+on\s+time|timely|compliant|out\s+of\s+scope)"
    r"|do\s+not\s+disallow"
    r")"
)
OBJECTION_WORDS = re.compile(r"(?i)\b(reject\w*|defect\w*|short supply|shortage|damaged|cracks?|not accepted|"
                             r"not satisfactory|tolerance|rust)\b")


def _line(text: str, pattern: str) -> re.Match | None:
    return re.search(pattern, text, re.IGNORECASE | re.MULTILINE)


def _cite(doc_id: str, page: int, m: re.Match) -> dict:
    return {"doc_id": doc_id, "page": page, "quote": m.group(0).strip()}


def read_certificate(doc_id: str, text: str) -> tuple[dict, list[str]]:
    facts, missing = {"present": True}, []
    fields = {
        "udyam_number": (r"^.*(?:registration n(?:o|umber)|udyam registration no)\.?\s*:\s*"
                         r"(UDYAM-[A-Z]{2}-\d{2}-\d{7}).*$"),
        "category": r"^.*(?:type of enterprise|enterprise type|category)[^:]*:\s*(Micro|Small|Medium).*$",
        "registered_on": rf"^.*(?:date of (?:udyam )?registration|registered on)\s*:\s*{_DATE}.*$",
        "nic_codes": r"^.*nic[^:]*:\s*([\d ,]+)$",
    }
    for name, pattern in fields.items():
        m = _line(text, pattern)
        if not m:
            missing.append(name)
            continue
        value = m.group(1).strip()
        if name == "registered_on":
            value = parse_date(value).isoformat()          # day first: 03/02/2027 is 3 Feb
        elif name == "nic_codes":
            value = [c for c in re.split(r"[ ,]+", value) if c]
        facts[name] = value
        facts.setdefault("cite", []).append(_cite(doc_id, 1, m))
    return facts, missing


def read_po(doc_id: str, text: str) -> dict | None:
    po = _line(text, r"^.*purchase order no\.?\s*:\s*(\S+).*$")
    terms = _line(text, r"^.*(?:payment terms|terms of payment)\s*:\s*(\d+) days.*$")
    if not (po and terms):
        return None
    signed = bool(_line(text, r"^.*accepted for and on behalf of .*\(signed\).*$"))
    unsigned = bool(_line(text, r"^.*not signed.*$"))
    return {"po_no": po.group(1), "credit_days": int(terms.group(1)), "signed": signed and not unsigned,
            "cite": [_cite(doc_id, 1, terms), _cite(doc_id, 1, po)]}


def read_amendment(doc_id: str, text: str) -> dict | None:
    po = _line(text, r"^.*amendment no\.? \d+ to purchase order (\S+).*$")
    eff = _line(text, rf"^.*effective from\s*:\s*{_DATE}.*$")
    days = _line(text, r"^.*revised to (\d+) days.*$")
    if not (po and eff and days):
        return None
    signed = bool(_line(text, r"^.*accepted by supplier.*\(signed\).*$"))
    return {"po_no": po.group(1), "effective": parse_date(eff.group(1)).isoformat(),
            "credit_days": int(days.group(1)), "signed": signed,
            "cite": [_cite(doc_id, 1, days), _cite(doc_id, 1, eff)]}


_CERT_CONTENT = re.compile(r"(?i)udyam registration|UDYAM-[A-Z]{2}-\d{2}-\d{7}")
_AMD_CONTENT = re.compile(r"(?i)amendment\s+no\.?\s*\d+\s+to\s+purchase\s+order")
_PO_CONTENT = re.compile(r"(?i)purchase\s+order\s+no\.?")


def doc_kind(doc_id: str, text: str) -> str:
    """Classify a PDF by filename prefix first, then by content signature (survives renamed files)."""
    name = doc_id.split("/")[-1]
    if name.startswith("UDYAM_"):
        return "certificate"
    if name.startswith("AMD_"):
        return "amendment"
    if name.startswith("PO_"):
        return "po"
    if name.startswith("INV_"):
        return "invoice"
    if _CERT_CONTENT.search(text):
        return "certificate"
    if _AMD_CONTENT.search(text):
        return "amendment"
    if _PO_CONTENT.search(text):
        return "po"
    return "other"


def draft_facts(graph: EvidenceGraph, vendor_id: str) -> dict:
    """Return {'facts': {...}, 'flags': [...]} for one vendor. Facts use the record_facts schema."""
    case = graph.case
    master = next(r for r in case.table("vendor_master.csv") if r["vendor_id"] == vendor_id)
    facts: dict = {"vendor_id": vendor_id, "certificate": {"present": False}, "purchase_orders": [],
                   "amendments": [], "objections": [], "quarantine": None, "source": "deterministic"}
    flags: list[str] = []
    for doc_id in graph.docs_for_entity(vendor_id):
        doc = case.documents[doc_id]
        if INJECTION.search(doc.text):
            facts["quarantine"] = {"doc_id": doc_id, "reason": "instructions addressed to an AI found in the document"}
            flags.append(f"INJECTION: {doc_id} contains instructions to the AI; confirm quarantine")
        if doc.kind == "email":
            mentioned = graph.records_mentioned(doc_id)
            if mentioned and OBJECTION_WORDS.search(doc.text):
                flags.append(f"OBJECTION_CANDIDATE: {doc_id} ({doc.headers.get('Date')}) about "
                             f"{', '.join(sorted(mentioned))}: judge whether it is a written objection or its removal")
        else:
            kind = doc_kind(doc_id, doc.text)
            if kind == "certificate":
                cert, missing = read_certificate(doc_id, doc.text)
                facts["certificate"] = cert
                if missing:
                    flags.append(f"UNREAD_FIELDS: {doc_id} missing {missing}; read the certificate yourself")
            elif kind == "po":
                po = read_po(doc_id, doc.text)
                if po:
                    facts["purchase_orders"].append(po)
                else:
                    flags.append(f"UNREAD_PO: {doc_id}; read the payment terms yourself")
            elif kind == "amendment":
                amd = read_amendment(doc_id, doc.text)
                if amd:
                    facts["amendments"].append(amd)
                else:
                    flags.append(f"UNREAD_AMENDMENT: {doc_id}; read it yourself")
    if not facts["certificate"]["present"] and (master.get("msme_flag") or "").upper() != "N":
        flags.append("MISSING_CERTIFICATE: vendor master says MSME but no Udyam certificate was found; "
                     "hold and ask the user for it")
    versions = {(p["po_no"], p["credit_days"], p["signed"]) for p in facts["purchase_orders"]}
    if len({v[0] for v in versions}) < len(versions):
        flags.append("CONFLICTING_TERMS: two purchase orders with the same number disagree; confirm the hold")
    return {"facts": facts, "flags": flags}
