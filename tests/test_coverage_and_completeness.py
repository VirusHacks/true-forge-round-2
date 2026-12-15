"""Evidence completeness tests: vendor-wide window fallback, spare-budget fill, batch expand, and coverage gate."""

from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path

import yaml

from harness.context.pack import build_pack
from harness.graph.store import EvidenceGraph
from harness.ingest.reader import CaseData, Document
from harness.mcp.server import build_server

ROOT = Path(__file__).resolve().parents[1]
DOMAIN_PATH = ROOT / "domains/msme_43bh/domain.yaml"
DOMAIN = yaml.safe_load(DOMAIN_PATH.read_text())
G2 = ROOT / "cases/samples/G2/case"


def _call(server, name: str, args: dict | None = None) -> str:
    res = asyncio.run(server.call_tool(name, args or {}))
    if isinstance(res, tuple):
        content = res[0]
    elif hasattr(res, "content"):
        content = res.content
    else:
        content = res
    return "".join(c.text for c in content if hasattr(c, "text"))


def test_keywordless_email_near_delivery_ranks_high_and_fits_in_pack(tmp_path):
    """An email saying 'We cannot proceed with the material supplied yesterday.' (no keywords,
    no invoice ID, sent 1 day after GRN) must get vendor-wide window priority and full text."""
    vendors = [{"_row": "V01", "vendor_id": "V01", "vendor_name": "Alpha Precision Ltd",
                "gstin": "27AABCA1111A1Z1", "udyam_number": "UDYAM-MH-26-0010001",
                "msme_flag": "Y", "msme_category": "Small"}]
    ledger = [{"_row": "L-1", "doc_no": "INV-1", "type": "INVOICE", "vendor_id": "V01",
               "date": "2027-03-01", "amount": "300000", "po_no": "PO-1",
               "expense_type": "REVENUE", "reference": ""}]
    grn = [{"_row": "G-1", "invoice_no": "INV-1", "received_on": "2027-03-01"}]
    docs = {
        "correspondence/EM-0087.txt": Document(
            "correspondence/EM-0087.txt", "email",
            ["From: stores@buyer.example\nTo: sales@alpha.example\nDate: 2027-03-02\n"
             "Subject: Alpha Precision Ltd - yesterday's supply\n\n"
             "Hi team,\nWe cannot proceed with the material supplied yesterday.\nRegards,\nStores"],
            {"From": "stores@buyer.example", "To": "sales@alpha.example",
             "Date": "2027-03-02", "Subject": "Alpha Precision Ltd - yesterday's supply"},
        ),
        "correspondence/EM-0001.txt": Document(
            "correspondence/EM-0001.txt", "email",
            ["From: accounts@buyer.example\nTo: sales@alpha.example\nDate: 2026-10-15\n"
             "Subject: Alpha Precision Ltd - Diwali wishes\n\nHappy Diwali to your whole team!"],
            {"From": "accounts@buyer.example", "To": "sales@alpha.example",
             "Date": "2026-10-15", "Subject": "Alpha Precision Ltd - Diwali wishes"},
        ),
    }
    case = CaseData(
        root=tmp_path,
        config={"case_id": "KW-LESS", "tax_year": {"start": "2026-04-01", "end": "2027-03-31"},
                "as_of": "2027-05-15", "tax_rate": 0.25168},
        tables={"vendor_master.csv": vendors, "ledger.csv": ledger, "grn.csv": grn},
        documents=docs,
    )
    graph = EvidenceGraph(case, DOMAIN)
    pack = build_pack(graph, DOMAIN, "V01")

    assert "We cannot proceed with the material supplied yesterday." in pack["text"]
    assert "near delivery date (no invoice ID)" in pack["text"]
    # Unused budget also includes the zero-score email in full instead of artificially hiding it.
    assert "Happy Diwali to your whole team!" in pack["text"]
    assert pack["receipt"]["excluded"] == []
    # EM-0087 (sent near delivery) must rank ahead of the unrelated October greeting.
    assert pack["text"].index("EM-0087.txt") < pack["text"].index("EM-0001.txt")


def test_coverage_gate_blocks_record_facts_until_stubbed_flagged_emails_are_expanded(tmp_path):
    """When one vendor has dozens of emails overflowing the 12K pack budget, any flagged email
    that was stubbed MUST be inspected via expand(doc_ids=[...]) before record_facts succeeds."""
    case_dir = tmp_path / "cases/G2_HUGE/case"
    shutil.copytree(G2, case_dir)

    # Add 35 verbose non-routine emails linked to V04 so the 12,000-char budget overflows and stubs
    # later flagged emails (including a keywordless "cannot proceed with the material" email).
    corr = case_dir / "correspondence"
    filler = "Detailed quality inspection appendix line for Precision Bearings Works. " * 12
    for i in range(30):
        (corr / f"EM-10{i:02d}.txt").write_text(
            f"From: accounts@acme-components.example\n"
            f"To: sales@precision-bearings-works.example\n"
            f"Date: 2027-03-04\n"
            f"Subject: Inspection note {i} for D1 (Precision Bearings Works)\n\n"
            f"Inspection note {i} referencing invoice D1: quality defect check under review.\n{filler}\n"
        )
    # Add the subtle keywordless objection email (no "reject"/"defect", far from window so it overflows to stub)
    (corr / "EM-9987.txt").write_text(
        "From: stores@acme-components.example\n"
        "To: sales@precision-bearings-works.example\n"
        "Date: 2026-11-10\n"
        "Subject: Precision Bearings Works - follow up\n\n"
        "We cannot proceed with the material supplied yesterday.\n"
    )

    server = build_server(DOMAIN_PATH, tmp_path / "cases")
    run = server.run_state
    server.open_case("G2_HUGE/case")

    pack_text = _call(server, "get_context_pack", {"entity_id": "V04"})
    assert "## Coverage required before record_facts" in pack_text
    unread_before = run.unread_flagged_docs("V04")
    assert "correspondence/EM-9987.txt" in unread_before
    assert len(unread_before) >= 2

    # Attempting to call record_facts BEFORE expanding stubbed flagged docs must be REJECTED.
    draft = run.drafts["V04"]["facts"]
    refused = _call(server, "record_facts", {"entity_id": "V04", "facts": draft})
    assert refused.startswith("Rejected; coverage incomplete")
    assert "correspondence/EM-9987.txt" in refused
    assert "V04" not in run.recorded

    # Batch-expand all unread flagged docs in chunks (proving batch expand works cleanly).
    while remaining := run.unread_flagged_docs("V04"):
        batch = remaining[:8]
        expanded = _call(server, "expand", {"doc_ids": batch})
        if "correspondence/EM-9987.txt" in batch:
            assert "We cannot proceed with the material supplied yesterday." in expanded

    assert run.unread_flagged_docs("V04") == []

    # Now record_facts succeeds!
    accepted = json.loads(_call(server, "record_facts", {"entity_id": "V04", "facts": draft}))
    assert accepted["recorded"] == "V04"

    # compute_review + verify_findings reports coverage complete.
    _call(server, "compute_review")
    verified = json.loads(_call(server, "verify_findings"))
    assert verified["verified"] is True
    assert verified["coverage"]["complete"] is True
    assert verified["coverage"]["stubbed_flagged_docs"] >= 2
    assert verified["coverage"]["expanded_docs"] >= len(unread_before)
