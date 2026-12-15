"""Scale, structured-packing, concurrency, crash-recovery, and telemetry tests for the generic harness."""

from __future__ import annotations

import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml
from starlette.testclient import TestClient

from harness.context.pack import build_pack
from harness.graph.store import EvidenceGraph
from harness.ingest.reader import CaseData, Document
from harness.mcp.server import build_server
from harness.state import load_checkpoint

ROOT = Path(__file__).resolve().parents[1]
DOMAIN_PATH = ROOT / "domains/msme_43bh/domain.yaml"
DOMAIN = yaml.safe_load(DOMAIN_PATH.read_text())


def _call(server, tool: str, args: dict | None = None) -> str:
    res = asyncio.run(server.call_tool(tool, args or {}))
    blocks = res.content if hasattr(res, "content") else (res[0] if isinstance(res, tuple) else res)
    return blocks[0].text


def test_rubric_ceiling_scale_graph_and_pack_speed(tmp_path: Path) -> None:
    """100 vendors, 2,000 invoices, 300 PDFs, 400 emails (700 docs) builds fast with >97% prefilter skip."""
    vendors = []
    ledger = []
    grn = []
    docs: dict[str, Document] = {}
    eid = 1
    gid = 1

    for v in range(1, 101):
        vid = f"V{v:03d}"
        udyam = f"UDYAM-MH-01-{v:07d}"
        gstin = f"27AAACA{v:04d}A1Z5"
        po_no = f"P-{v:03d}01"
        vendors.append({
            "_row": vid, "vendor_id": vid, "vendor_name": f"Scale Supplier {v:03d} Pvt Ltd",
            "gstin": gstin, "udyam_number": udyam, "msme_flag": "Y", "msme_category": "Small",
        })
        docs[f"documents/UDYAM_{vid}.pdf"] = Document(
            f"documents/UDYAM_{vid}.pdf", "pdf",
            [f"UDYAM REGISTRATION CERTIFICATE\nUdyam Registration Number: {udyam}\n"
             f"Name: Scale Supplier {v:03d} Pvt Ltd\nCategory: Small\nNIC: 25910"],
        )
        docs[f"documents/PO_{po_no}.pdf"] = Document(
            f"documents/PO_{po_no}.pdf", "pdf",
            [f"Purchase Order No.: {po_no}\nVendor: Scale Supplier {v:03d} Pvt Ltd\n"
             f"Payment Terms: 30 days from acceptance\nSigned by Supplier"],
        )
        if v <= 100:
            docs[f"documents/INV_{vid}_01.pdf"] = Document(
                f"documents/INV_{vid}_01.pdf", "pdf",
                [f"Tax Invoice INV-{vid}-001\nPO: {po_no}\nAmount: 100000"],
            )
        for j in range(1, 21):
            inv_no = f"INV-{vid}-{j:03d}"
            ledger.append({
                "_row": f"E{eid:05d}", "entry_id": f"E{eid:05d}", "date": "2027-02-15",
                "vendor_id": vid, "type": "INVOICE", "doc_no": inv_no,
                "amount": "100000", "reference": "", "po_no": po_no, "expense_type": "REVENUE",
            })
            grn.append({
                "_row": f"G{gid:05d}", "grn_no": f"G{gid:05d}", "invoice_no": inv_no,
                "received_on": "2027-02-18",
            })
            eid += 1
            gid += 1
        for m in range(1, 5):
            mid = f"correspondence/mail_{vid}_{m}.txt"
            inv_ref = f"INV-{vid}-00{m}"
            docs[mid] = Document(
                mid, "email",
                [f"From: ap@buyer.example\nTo: ops@s{v}.example\nDate: 2027-02-22\n"
                 f"Subject: Query on {inv_ref}\n\nChecking delivery status for {inv_ref} under {po_no}."],
                {"From": "ap@buyer.example", "To": f"ops@s{v}.example",
                 "Date": "2027-02-22", "Subject": f"Query on {inv_ref}"},
            )

    case = CaseData(
        root=tmp_path,
        config={"case_id": "SCALE-100", "tax_year": {"start": "2026-04-01", "end": "2027-03-31"},
                "as_of": "2027-05-15", "tax_rate": 0.25168},
        tables={"vendor_master.csv": vendors, "ledger.csv": ledger, "grn.csv": grn},
        documents=docs,
    )
    assert len(vendors) == 100
    assert len(ledger) == 2000
    assert len(docs) == 700

    graph = EvidenceGraph(case, DOMAIN)
    stats = graph.stats()
    assert stats["documents"] == 700
    assert stats["linked_documents"] == 700
    assert stats["build_ms"] < 3000, f"Graph build too slow at ceiling scale: {stats['build_ms']}ms"
    assert stats["prefilter_skips"] > 500_000
    assert graph.regex_checks / graph.total_pairs < 0.03

    t0 = time.perf_counter()
    for v in range(1, 21):
        pack = build_pack(graph, DOMAIN, f"V{v:03d}")
        assert pack["chars"] <= DOMAIN["pack"]["budget_chars"]
        assert "sections" in pack["receipt"]
    pack_ms = (time.perf_counter() - t0) * 1000
    assert pack_ms < 2000, f"20 entity packs took {pack_ms:.0f}ms"


def test_oversized_entity_pack_preserves_correspondence_and_gaps(tmp_path: Path) -> None:
    """Even with 60 invoices + a 16K-char PO PDF, structured budgeting keeps bottom signature, emails, and Gaps."""
    vid = "VBIG"
    po_no = "P-BIG-01"
    vendors = [{
        "_row": vid, "vendor_id": vid, "vendor_name": "Mega Fabricators Pvt Ltd",
        "gstin": "27AAACB9999A1Z5", "udyam_number": "UDYAM-MH-01-9999999",
        "msme_flag": "Y", "msme_category": "Small",
    }]
    ledger = []
    grn = []
    for i in range(1, 61):
        inv = f"BIG-{i:03d}"
        ledger.append({
            "_row": f"E{i:03d}", "entry_id": f"E{i:03d}", "date": "2027-02-01",
            "vendor_id": vid, "type": "INVOICE", "doc_no": inv, "amount": "50000",
            "reference": "", "po_no": po_no, "expense_type": "REVENUE",
        })
        grn.append({"_row": f"G{i:03d}", "grn_no": f"G{i:03d}", "invoice_no": inv, "received_on": "2027-02-05"})

    filler = ("Standard commercial boilerplate clause covering packaging, freight, and insurance. " * 220)
    huge_po = (
        f"Purchase Order No.: {po_no}\nPayment Terms: 45 days from acceptance\n"
        f"{filler}\n"
        "SUPPLIER ACCEPTANCE SIGNATURE: Signed by Director, Mega Fabricators Pvt Ltd on 2026-04-10."
    )
    docs = {
        f"documents/PO_{po_no}.pdf": Document(f"documents/PO_{po_no}.pdf", "pdf", [huge_po]),
        "correspondence/obj_01.txt": Document(
            "correspondence/obj_01.txt", "email",
            ["From: qa@buyer.example\nTo: sales@mega.example\nDate: 2027-02-09\n"
             "Subject: Defect rejection on BIG-001\n\nGoods for BIG-001 rejected due to cracked housings."],
            {"From": "qa@buyer.example", "To": "sales@mega.example",
             "Date": "2027-02-09", "Subject": "Defect rejection on BIG-001"},
        ),
    }
    case = CaseData(
        root=tmp_path,
        config={"case_id": "OVERSIZED-1", "tax_year": {"start": "2026-04-01", "end": "2027-03-31"},
                "as_of": "2027-05-15", "tax_rate": 0.25168},
        tables={"vendor_master.csv": vendors, "ledger.csv": ledger, "grn.csv": grn},
        documents=docs,
    )
    tight_domain = {**DOMAIN, "pack": {**DOMAIN["pack"], "budget_chars": 6000}}
    graph = EvidenceGraph(case, tight_domain)
    pack = build_pack(graph, tight_domain, vid)

    text = pack["text"]
    assert len(text) <= 6200
    assert "## Master record" in text
    assert "SUPPLIER ACCEPTANCE SIGNATURE" in text          # tail survived head+tail excerpting!
    assert "call expand(" in text
    assert "cracked housings" in text                       # critical objection email NOT sliced off!
    assert "## Gaps (expected evidence not found)" in text  # missing Udyam certificate gap NOT sliced off!
    assert "no Udyam certificate found" in text
    assert f"documents/PO_{po_no}.pdf" in pack["receipt"].get("truncated_docs", [])
    assert pack["receipt"]["sections"]["gaps"] > 0


def _draft_from_pack(server, entity_id: str) -> dict:
    pack = _call(server, "get_context_pack", {"entity_id": entity_id})
    return json.loads(
        pack.split("## Draft facts from the first pass (check and correct)\n")[1].split("\n\n## Flags")[0]
    )


def _g2_ground_truth_facts(server) -> dict[str, dict]:
    corr = ROOT / "cases/samples/G2/case/correspondence"
    raised_doc = next(f"correspondence/{p.name}" for p in sorted(corr.glob("*.txt"))
                      if "The consignment is not accepted" in p.read_text() and "D1" in p.read_text())
    removed_doc = next(f"correspondence/{p.name}" for p in sorted(corr.glob("*.txt"))
                       if "the defect has been rectified" in p.read_text() and "D1" in p.read_text())
    v04 = _draft_from_pack(server, "V04")
    v04["objections"] = [{
        "invoice_no": "D1",
        "raised_on": "2027-03-05",
        "removed_on": "2027-03-15",
        "cite_raised": {"doc_id": raised_doc, "page": 1,
                        "quote": "The consignment is not accepted"},
        "cite_removed": {"doc_id": removed_doc, "page": 1,
                         "quote": "the defect has been rectified"},
    }]
    return {
        "V04": v04,
        "V05": _draft_from_pack(server, "V05"),
        "V06": _draft_from_pack(server, "V06"),
    }


def test_parallel_subagent_record_facts_is_thread_safe() -> None:
    server = build_server(DOMAIN_PATH, ROOT / "cases")
    server.open_case("samples/G2/case")
    truth = _g2_ground_truth_facts(server)

    def worker(item: tuple[str, dict]) -> dict:
        vid, facts = item
        return json.loads(_call(server, "record_facts", {"entity_id": vid, "facts_json": json.dumps(facts)}))

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(worker, truth.items()))

    assert {r["recorded"] for r in results} == {"V04", "V05", "V06"}
    # trace.jsonl must have zero torn/corrupted lines under concurrent appends.
    trace_lines = (server.run_state.run_dir / "trace.jsonl").read_text().splitlines()
    parsed = [json.loads(line) for line in trace_lines]
    assert sum(1 for e in parsed if e["tool"] == "record_facts") == 3

    _call(server, "compute_review")
    ver = json.loads(_call(server, "verify_findings"))
    assert ver["verified"] is True
    assert ver["disallowed_total"] == 350000
    assert ver["tax_effect"] == 88088


def test_crash_recovery_restores_mid_review_checkpoint() -> None:
    """Simulate a server restart mid-review: V04 recorded before crash, V05/V06 recorded after restore."""
    # Process 1: starts case, records V04, then "crashes" (object discarded).
    server_1 = build_server(DOMAIN_PATH, ROOT / "cases")
    server_1.open_case("samples/G2/case")
    truth = _g2_ground_truth_facts(server_1)
    r1 = json.loads(_call(server_1, "record_facts", {"entity_id": "V04", "facts_json": json.dumps(truth["V04"])}))
    assert r1["recorded"] == "V04"
    run_dir = server_1.run_state.run_dir
    assert run_dir is not None
    cp = load_checkpoint(run_dir)
    assert cp is not None and cp["stage"] == "started" and list(cp["recorded"]) == ["V04"]

    # Process 2: fresh server restores from run_dir/checkpoint.json without re-doing V04.
    server_2 = build_server(DOMAIN_PATH, ROOT / "cases")
    server_2.restore_run(run_dir)
    assert "V04" in server_2.run_state.recorded
    recheck = json.loads(_call(server_2, "start_case"))
    assert recheck["already_started"] is True
    assert recheck["recorded"] == ["V04"]

    # Complete remaining vendors, verify, and release.
    for vid in ("V05", "V06"):
        rec = json.loads(_call(server_2, "record_facts", {"entity_id": vid, "facts_json": json.dumps(truth[vid])}))
        assert rec["recorded"] == vid
    _call(server_2, "compute_review")
    ver = json.loads(_call(server_2, "verify_findings"))
    assert ver["verified"] is True
    assert ver["disallowed_total"] == 350000
    assert ver["tax_effect"] == 88088

    rel = json.loads(_call(server_2, "release_payment_batch", {"findings_hash": ver["findings_hash"]}))
    assert rel["released"] is True
    assert load_checkpoint(run_dir)["stage"] == "released"


def test_health_endpoint_reports_telemetry() -> None:
    server = build_server(DOMAIN_PATH, ROOT / "cases")
    started = json.loads(server.open_case("samples/G1/case"))
    assert "timings_ms" in started
    assert started["timings_ms"]["ingest_ms"] >= 0
    assert started["timings_ms"]["graph_ms"] >= 0

    client = TestClient(server.streamable_http_app())
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["domain"] == "msme_43bh"
    assert body["stage"] == "started"
    assert body["timings"]["pdfs"] >= 1
