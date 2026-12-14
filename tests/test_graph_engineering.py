"""Graph engineering tests: content-based PDF classification, shared-doc detection, link provenance."""

import shutil
from pathlib import Path

import yaml
from reportlab.pdfgen import canvas

from domains.msme_43bh import extract
from harness.context.pack import build_pack
from harness.graph.store import EvidenceGraph
from harness.ingest.reader import load_case

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = yaml.safe_load((ROOT / "domains/msme_43bh/domain.yaml").read_text())
G1 = ROOT / "cases/samples/G1/case"


def test_renamed_udyam_and_po_pdfs_classified_by_content(tmp_path):
    dst = tmp_path / "case"
    shutil.copytree(G1, dst)
    (dst / "documents/UDYAM_V01.pdf").rename(dst / "documents/supplier_cert_v01.pdf")
    (dst / "documents/PO_P-101.pdf").rename(dst / "documents/agreement_101.pdf")

    case = load_case(dst, DOMAIN)
    graph = EvidenceGraph(case, DOMAIN)
    pack = build_pack(graph, DOMAIN, "V01")

    included_ids = {i["doc_id"] for i in pack["receipt"]["included"]}
    assert "documents/supplier_cert_v01.pdf" in included_ids
    assert "documents/agreement_101.pdf" in included_ids
    assert pack["receipt"]["gaps"] == []

    draft = extract.draft_facts(graph, "V01")
    assert draft["facts"]["certificate"]["present"] is True
    assert draft["facts"]["certificate"]["category"] == "Micro"
    assert len(draft["facts"]["purchase_orders"]) == 1
    assert draft["facts"]["purchase_orders"][0]["credit_days"] == 30


def test_shared_pdf_linking_two_vendors_is_detected_and_tagged(tmp_path):
    dst = tmp_path / "case"
    shutil.copytree(G1, dst)
    shared = dst / "documents/PO_SHARED.pdf"
    c = canvas.Canvas(str(shared))
    c.drawString(50, 750, "Purchase Order No.: P-101 (also references P-201)")
    c.drawString(50, 730, "Payment Terms: 45 days from acceptance")
    c.save()

    case = load_case(dst, DOMAIN)
    graph = EvidenceGraph(case, DOMAIN)
    assert graph.entities_for_doc("documents/PO_SHARED.pdf") == ["V01", "V02"]
    assert "documents/PO_SHARED.pdf" in graph.shared_docs("pdf")
    assert graph.stats()["shared_documents"] >= 1

    pack = build_pack(graph, DOMAIN, "V01")
    assert "documents/PO_SHARED.pdf" in pack["receipt"].get("shared_documents", {})
    assert "[SHARED with V02]" in pack["text"]


def test_link_reasons_provide_auditable_provenance():
    case = load_case(G1, DOMAIN)
    graph = EvidenceGraph(case, DOMAIN)
    reasons = graph.link_reasons("V01", "documents/UDYAM_V01.pdf")
    assert reasons and any(r["via"] in ("udyam_number", "vendor_name", "gstin") for r in reasons)
