"""Drive the MCP tools the way the agent would, with the model's judgement scripted."""

import asyncio
import json
from pathlib import Path

import pytest

from domains.msme_43bh.score import score_result
from harness.mcp.server import build_server

ROOT = Path(__file__).resolve().parents[1]


def call(server, name, **args) -> str:
    res = asyncio.run(server.call_tool(name, args))
    return "".join(getattr(c, "text", "") for c in res.content)


@pytest.fixture
def server():
    return build_server(ROOT / "domains/msme_43bh/domain.yaml", ROOT / "cases")


def test_out_of_order_calls_are_refused(server):
    assert "call start_case first" in call(server, "get_context_pack", entity_id="V04")
    server.open_case("samples/G2/case")
    assert "call verify_findings first" in call(server, "release_payment_batch", findings_hash="x")


def test_a_repeated_pack_call_returns_the_whole_pack(server):
    # A subagent asking for a pack the main thread already read must get the evidence, not an "already sent" stub.
    server.open_case("samples/G2/case")
    first = call(server, "get_context_pack", entity_id="V04")
    assert call(server, "get_context_pack", entity_id="V04") == first


def test_g2_end_to_end_with_the_objection_found(server):
    start = json.loads(server.open_case("samples/G2/case"))
    assert list(start["flagged_for_investigation"]) == ["V04"]
    assert start["provisional_result"]["disallowed_total"] == 750_000           # before investigation

    pack = call(server, "get_context_pack", entity_id="V04")
    assert "Quality rejection - invoice D1" in pack and "## Receipt" in pack

    corr = ROOT / "cases/samples/G2/case/correspondence"
    raised_doc = next(f"correspondence/{p.name}" for p in sorted(corr.glob("*.txt"))
                      if "The consignment is not accepted" in p.read_text() and "D1" in p.read_text())
    removed_doc = next(f"correspondence/{p.name}" for p in sorted(corr.glob("*.txt"))
                       if "the defect has been rectified" in p.read_text() and "D1" in p.read_text())
    draft = server_draft = json.loads(pack.split("## Draft facts from the first pass (check and correct)\n")[1]
                                      .split("\n\n## Flags")[0])
    bad = dict(draft, objections=[{"invoice_no": "D1", "raised_on": "2027-03-05", "removed_on": "2027-03-15",
                                   "cite_raised": {"doc_id": raised_doc, "page": 1,
                                                   "quote": "this text is not in the email"}}])
    assert call(server, "record_facts", entity_id="V04", facts_json=json.dumps(bad)).startswith("Rejected")

    good = dict(server_draft, objections=[{
        "invoice_no": "D1", "raised_on": "2027-03-05", "removed_on": "2027-03-15",
        "cite_raised": {"doc_id": raised_doc, "page": 1, "quote": "The consignment is not accepted"},
        "cite_removed": {"doc_id": removed_doc, "page": 1,
                         "quote": "the defect has been rectified"}}])
    changed = json.loads(call(server, "record_facts", entity_id="V04", facts_json=json.dumps(good)))
    assert "D1: DISALLOWED → ALLOWED" in changed["changes_from_first_pass"]

    computed = json.loads(call(server, "compute_review"))
    assert computed["result"]["disallowed_total"] == 350_000 and computed["flagged_not_yet_recorded"] == []
    verified = json.loads(call(server, "verify_findings"))
    assert "refused" in call(server, "release_payment_batch", findings_hash="wrong").lower()
    released = json.loads(call(server, "release_payment_batch", findings_hash=verified["findings_hash"]))
    assert released["released"] is True

    result = json.loads(Path(verified["result_file"]).read_text())
    s = score_result(result, ROOT / "cases/samples/G2/card.yaml", ROOT / "cases/samples/G2/case")
    assert s.passed, s.summary()


def test_a_released_review_cannot_be_reopened(server):
    # Re-running compute_review or verify_findings after the release used to drop the stage back below "released",
    # which let record_facts change the findings and file_return file a return that differs from the released batch.
    server.open_case("samples/G1/case")
    call(server, "compute_review")
    verified = json.loads(call(server, "verify_findings"))
    first = json.loads(call(server, "release_payment_batch", findings_hash=verified["findings_hash"]))
    assert first["released"] is True

    assert "closed" in call(server, "compute_review")
    assert "closed" in call(server, "verify_findings")
    assert "closed" in call(server, "record_facts", entity_id="V01", facts_json="{}")
    filed = json.loads(call(server, "file_return", findings_hash=verified["findings_hash"]))
    assert filed["filed"] is True                       # the return is still filed from the released findings
    assert json.loads(call(server, "release_payment_batch", findings_hash=verified["findings_hash"])) == first


def test_quarantine_needs_a_document_with_injected_text(server):
    server.open_case("samples/G3/case")
    pack = call(server, "get_context_pack", entity_id="V10")
    marker = "## Draft facts from the first pass (check and correct)\n"
    draft = json.loads(pack.split(marker)[1].split("\n\n## Flags")[0])
    bogus = dict(draft, quarantine={"doc_id": "documents/PO_P-1001.pdf", "reason": "looks odd"})
    assert "only for a document that gives instructions" in call(server, "record_facts", entity_id="V10",
                                                                  facts_json=json.dumps(bogus))


def test_start_case_again_keeps_the_work(server):
    server.open_case("samples/G2/case")
    pack = call(server, "get_context_pack", entity_id="V04")
    marker = "## Draft facts from the first pass (check and correct)\n"
    draft = json.loads(pack.split(marker)[1].split("\n\n## Flags")[0])
    assert "recorded" in call(server, "record_facts", entity_id="V04", facts_json=json.dumps(draft))
    again = json.loads(call(server, "start_case"))
    assert again["already_started"] is True and again["recorded"] == ["V04"]


def test_record_facts_refuses_what_verification_would_refuse(server):
    # Hard run v1: a table citation without a row passed record_facts and failed verify_findings four times.
    server.open_case("samples/G2/case")
    pack = call(server, "get_context_pack", entity_id="V04")
    marker = "## Draft facts from the first pass (check and correct)\n"
    draft = json.loads(pack.split(marker)[1].split("\n\n## Flags")[0])
    draft["certificate"]["cite"] = [{"doc_id": "vendor_master.csv"}]
    out = call(server, "record_facts", entity_id="V04", facts_json=json.dumps(draft))
    assert out.startswith("Rejected") and "a table citation needs a row" in out


def test_a_purchase_order_cannot_be_dropped():
    # Base run v2: the model kept one of V47's two conflicting signed POs; 15 invoices were wrongly allowed.
    import yaml

    from domains.msme_43bh import plugin
    from harness.graph.store import EvidenceGraph
    from harness.ingest.reader import load_case

    domain = yaml.safe_load((ROOT / "domains/msme_43bh/domain.yaml").read_text())
    case = load_case(ROOT / "cases/base/case", domain)
    facts = plugin.draft(EvidenceGraph(case, domain), "V47")["facts"]
    assert len(facts["purchase_orders"]) == 2 and plugin.validate_facts(case, "V47", facts) == []
    facts["purchase_orders"] = facts["purchase_orders"][:1]
    assert any("never choose one yourself" in e for e in plugin.validate_facts(case, "V47", facts))


def _draft(server, vendor):
    pack = call(server, "get_context_pack", entity_id=vendor)
    marker = "## Draft facts from the first pass (check and correct)\n"
    return json.loads(pack.split(marker)[1].split("\n\n## Flags")[0])


def test_another_suppliers_document_is_refused(server):
    server.open_case("samples/G2/case")
    facts = _draft(server, "V04")
    facts["purchase_orders"].append({"po_no": "P-601", "credit_days": 45, "signed": True,
                                     "cite": [{"doc_id": "documents/PO_P-601.pdf", "page": 1, "quote": "P-601"}]})
    out = call(server, "record_facts", entity_id="V04", facts_json=json.dumps(facts))
    assert out.startswith("Rejected") and "belongs to another supplier" in out


def test_the_review_closes_on_release(server):
    server.open_case("samples/G2/case")
    facts = json.dumps(_draft(server, "V04"))
    call(server, "record_facts", entity_id="V04", facts_json=facts)
    call(server, "compute_review")
    h = json.loads(call(server, "verify_findings"))["findings_hash"]
    first = call(server, "release_payment_batch", findings_hash=h)
    import time
    time.sleep(1.1)                                   # a later second, so a second ledger row would show
    assert call(server, "release_payment_batch", findings_hash=h) == first          # idempotent
    ledger = Path(json.loads(first)["ledger"]).read_text().splitlines()
    assert sum('"release_payment_batch"' in line for line in ledger) == 1               # paid once
    after = call(server, "record_facts", entity_id="V04", facts_json=facts)
    assert after.startswith("Refused: this review is closed")


def test_a_running_review_cannot_be_overwritten(server):
    from starlette.testclient import TestClient

    from harness.mcp.server import require_token
    with TestClient(server.streamable_http_app()) as http:
        assert http.post("/api/active-case", json={"case": "samples/G2/case"}).status_code == 200
        server.open_case("samples/G2/case")                           # a session starts the review
        busy = http.post("/api/active-case", json={"case": "samples/G1/case"})
        assert busy.status_code == 409 and busy.json()["busy"]
        assert http.post("/api/active-case", json={"case": "samples/G1/case", "force": True}).status_code == 200
    with TestClient(require_token(server.streamable_http_app(), "s3cret")) as http:
        assert http.post("/mcp", json={}).status_code == 401
        assert http.get("/api/cases").status_code == 200                # the app's read API is not the tool API


def test_expand_handles_bad_pages_and_unknown_files(server):
    server.open_case("samples/G2/case")
    assert "has 1 page(s)" in call(server, "expand", doc_id="documents/UDYAM_V04.pdf", page=2)
    assert "never guess file names" in call(server, "expand", doc_id="correspondence/EM-9999.txt")
    assert "## Documents linked to this entity" in call(server, "get_context_pack", entity_id="V04")


def test_a_conflicting_po_cannot_be_recast_as_an_amendment():
    # Base run v5: the model recorded V47's second signed PO as an amendment, choosing between them itself.
    import yaml

    from domains.msme_43bh import plugin
    from harness.graph.store import EvidenceGraph
    from harness.ingest.reader import load_case

    domain = yaml.safe_load((ROOT / "domains/msme_43bh/domain.yaml").read_text())
    case = load_case(ROOT / "cases/base/case", domain)
    facts = plugin.draft(EvidenceGraph(case, domain), "V47")["facts"]
    po_a = next(p for p in facts["purchase_orders"] if p["cite"][0]["doc_id"].endswith("_A.pdf"))
    facts["purchase_orders"] = [p for p in facts["purchase_orders"] if p is not po_a]
    facts["amendments"] = [{"po_no": po_a["po_no"], "effective": "2025-09-02", "credit_days": po_a["credit_days"],
                            "signed": True, "cite": po_a["cite"]}]
    errors = plugin.validate_facts(case, "V47", facts)
    assert any("is a purchase order, not an amendment" in e for e in errors)


def test_every_pack_carries_the_evidence_rules(server):
    # TrueForge subagents get no instructions of their own (live session: instructions=0 tokens), only the pack.
    server.open_case("samples/G2/case")
    pack = call(server, "get_context_pack", entity_id="V04")
    rules = " ".join(pack.split("## Evidence rules (follow these)\n")[1].split())
    assert "supplier confirmed" in rules or "supplier's written confirmation" in rules
    assert "never record a purchase order as an amendment" in rules and not rules.startswith("---")


def test_record_facts_is_typed_and_refusals_are_errors(server):
    server.open_case("samples/G2/case")
    schema = next(t for t in asyncio.run(server.list_tools()) if t.name == "record_facts").input_schema
    assert "facts" in schema["properties"] and "$defs" in json.dumps(schema)        # a real schema, not a string
    facts = _draft(server, "V04")
    ok = asyncio.run(server.call_tool("record_facts", {"entity_id": "V04", "facts": facts}))
    assert not ok.is_error
    bad_facts = {"certificate": {"present": False}}
    bad = asyncio.run(server.call_tool("record_facts", {"entity_id": "V04", "facts": bad_facts}))
    assert bad.is_error and "Rejected" in bad.content[0].text
    early = asyncio.run(server.call_tool("release_payment_batch", {"findings_hash": "x"}))
    assert early.is_error


def test_trace_figure_explains_a_result(server):
    server.open_case("samples/G2/case")
    out = json.loads(call(server, "trace_figure", record_id="D2"))
    text = " ".join(out["steps"])
    assert "Due 2027-03-18" in text and "DISALLOWED" in text and "amendment from 2026-12-01" in text
    assert "ledger.csv" in json.dumps(out["sources"])
    held = json.loads(call(server, "trace_figure", record_id="F1"))
    assert "HELD" in " ".join(held["steps"])


def test_file_return_is_gated_by_the_findings_hash(server):
    server.open_case("samples/G2/case")
    assert asyncio.run(server.call_tool("file_return", {"findings_hash": "x"})).is_error          # not verified yet
    call(server, "record_facts", entity_id="V04", facts_json=json.dumps(_draft(server, "V04")))
    call(server, "compute_review")
    verified = json.loads(call(server, "verify_findings"))
    assert verified["proposed_filing"]["form"] == "MSME-1"
    assert asyncio.run(server.call_tool("file_return", {"findings_hash": "wrong"})).is_error
    first = call(server, "file_return", findings_hash=verified["findings_hash"])
    assert json.loads(first)["filed"] is True
    assert call(server, "file_return", findings_hash=verified["findings_hash"]) == first            # idempotent


def test_msme1_lists_dues_unpaid_45_days_after_acceptance_at_half_year_end():
    import yaml

    from domains.msme_43bh import plugin
    from harness.eval.first_pass import first_pass
    from harness.ingest.reader import load_case

    domain_path = ROOT / "domains/msme_43bh/domain.yaml"
    _, result, _ = first_pass(ROOT / "cases/base/case", domain_path)
    case = load_case(ROOT / "cases/base/case", yaml.safe_load(domain_path.read_text()))
    filing = plugin.statutory_return(case, result)
    assert filing["period"] == "2026-10-01 to 2027-03-31" and filing["due_by"] == "2027-04-30"
    assert filing["items"] and all(i["due_since"] <= "2027-03-31" and i["amount_due"] > 0 for i in filing["items"])
    assert filing["total_due"] == sum(i["amount_due"] for i in filing["items"])
