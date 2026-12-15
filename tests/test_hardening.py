"""Hardening tests: duplicate entry_id, MSME-1 V3 buckets, NIC 45403, SSRF, and start-review race."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import shutil
from pathlib import Path

import pytest
import yaml
from starlette.testclient import TestClient

from domains.msme_43bh import plugin
from domains.msme_43bh.facts import Case, Certificate, Invoice, MasterRow, PurchaseOrder, Vendor
from domains.msme_43bh.oracle.oracle import expected_answers
from domains.msme_43bh.rules import review
from harness.ingest.validate import ingest_case
from harness.mcp.server import build_server
from harness.workspace.store import check_settings
from harness.workspace.tally import TallyClient, TallyError, validate_tally_url

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = ROOT / "domains/msme_43bh/domain.yaml"
G1 = ROOT / "cases/samples/G1/case"


def _call(server, tool: str, **args) -> str:
    return "".join(getattr(c, "text", "") for c in asyncio.run(server.call_tool(tool, args)).content)


def test_excel_copy_paste_duplicate_payment_same_entry_id_held_as_duplicate_payment(tmp_path):
    """Duplicating a payment row WITHOUT changing entry_id must NOT collapse into one row."""
    case_dir = tmp_path / "G1/case"
    shutil.copytree(G1, case_dir)
    ledger = case_dir / "ledger.csv"
    lines = ledger.read_text().splitlines()
    pay_line = next(x for x in lines if ",PAY-2," in x)
    ledger.write_text("\n".join([*lines, pay_line]) + "\n")

    srv = build_server(DOMAIN, tmp_path)
    started = json.loads(srv.open_case("G1/case"))
    assert started["data_problems_held"].get("A2") == "DUPLICATE_PAYMENT"


def test_form_msme1_v3_july_2024_four_buckets():
    domain = yaml.safe_load(DOMAIN.read_text())
    case, _, _ = ingest_case(ROOT / "cases/base/case", domain)
    assert case is not None
    # Run deterministic facts on base case to check V3 buckets populate across paid & unpaid invoices
    from harness.graph.store import EvidenceGraph
    g = EvidenceGraph(case, domain)
    facts = {r["vendor_id"]: plugin.draft(g, r["vendor_id"])["facts"] for r in case.table("vendor_master.csv")}
    _, res = plugin.compute(case, facts)
    ret = plugin.statutory_return(case, res)
    assert ret["form"] == "MSME-1"
    assert "15 July 2024" in ret["version"]
    assert ret["filing_required"] is True
    buckets = ret["v3_buckets"]
    assert set(buckets) == {
        "paid_within_45_days",
        "paid_after_45_days",
        "outstanding_within_45_days",
        "outstanding_over_45_days",
    }
    assert buckets["outstanding_over_45_days"]["count"] == len(ret["items"])
    assert buckets["outstanding_over_45_days"]["amount"] == ret["total_due"]
    assert buckets["paid_after_45_days"]["count"] == len(ret["late_paid_items"])
    assert buckets["paid_within_45_days"]["count"] > 0
    assert buckets["paid_after_45_days"]["count"] > 0


def test_nic_45403_motorcycle_repair_is_service_in_engine_and_oracle(tmp_path):
    v = Vendor(
        id="V1", name="Pune Two-Wheeler Service", gstin="27AABCP1111A1Z1",
        master=MasterRow("Y", "Micro", "UDYAM-MH-26-0010001"),
        certificate=Certificate("UDYAM-MH-26-0010001", "Micro", dt.date(2021, 5, 1), ("45403",)),
        pos=(PurchaseOrder("P-1", 30, True),),
    )
    inv = Invoice("I1", "V1", dt.date(2027, 3, 1), 100_000, "P-1", dt.date(2027, 3, 1))
    case = Case("T1", dt.date(2026, 4, 1), dt.date(2027, 5, 15), "0.25168", "year_end_review", (v,), (inv,), ())
    rv = review(case)
    assert rv.invoices[0].status == "DISALLOWED"

    card = tmp_path / "card.yaml"
    card.write_text(yaml.safe_dump({
        "case_id": "T1", "tax_year_start": dt.date(2026, 4, 1), "as_of": dt.date(2027, 5, 15), "tax_rate": "0.25168",
        "vendors": [{"id": "V1", "gstin": "27AABCP1111A1Z1", "master": {"msme_flag": "Y"},
                     "certificate": {"udyam_number": "UDYAM-MH-26-0010001", "category": "Micro",
                                     "registered_on": dt.date(2021, 5, 1), "nic_codes": ["45403"]},
                     "pos": [{"po_no": "P-1", "credit_days": 30, "signed": True}]}],
        "invoices": [{"invoice_no": "I1", "vendor": "V1", "date": dt.date(2027, 3, 1),
                      "amount": 100_000, "po_no": "P-1", "received_on": dt.date(2027, 3, 1)}],
        "payments": [], "credit_notes": [],
    }))
    ans = expected_answers(card)
    assert ans["invoices"]["I1"]["status"] == "DISALLOWED"
    assert ans["disallowed_total"] == rv.disallowed_total == 100_000


def test_prior_year_invoice_emits_explicit_warning():
    v = Vendor(
        id="V1", name="Test", gstin="27AABCP1111A1Z1",
        master=MasterRow("Y", "Micro", "UDYAM-MH-26-0010001"),
        certificate=Certificate("UDYAM-MH-26-0010001", "Micro", dt.date(2021, 5, 1), ("25910",)),
        pos=(PurchaseOrder("P-1", 30, True),),
    )
    old_inv = Invoice("OLD-1", "V1", dt.date(2026, 2, 10), 50_000, "P-1", dt.date(2026, 2, 10))
    case = Case("T2", dt.date(2026, 4, 1), dt.date(2027, 5, 15), "0.25168", "year_end_review", (v,), (old_inv,), ())
    rv = review(case)
    assert any("prior-year invoice" in w for w in rv.warnings)


@pytest.mark.parametrize("bad_url", [
    "http://169.254.169.254/latest/meta-data/",
    "http://169.254.169.254",
    "http://trueforge:8790",
    "http://harness:8765",
    "http://router:8780",
    "http://127.0.0.1:8790",
    "http://localhost:8765",
    "http://metadata.google.internal",
    "ftp://127.0.0.1:9000",
])
def test_tally_ssrf_guard_blocks_metadata_and_internal_services(bad_url):
    with pytest.raises(TallyError):
        validate_tally_url(bad_url)
    with pytest.raises(TallyError):
        TallyClient(bad_url)
    settings = {
        "name": "Test Co", "gstin": "", "tax_rate": "0.25168",
        "intake": {"allowed_senders": []},
        "alerts": {"recipients": [], "lead_days": 7, "send_hour": 9, "weekly_day": "mon"},
        "tally": {"enabled": True, "url": bad_url, "every_hours": 6,
                  "receipt_date_from": "voucher_date", "unmarked_suppliers": "unknown"},
    }
    assert check_settings(settings) != []


def test_tally_ssrf_guard_allows_standard_tally_port():
    assert validate_tally_url("http://127.0.0.1:9000/") == "http://127.0.0.1:9000"
    assert validate_tally_url("http://192.168.1.50:9000") == "http://192.168.1.50:9000"


def test_start_review_rejects_concurrent_double_click(tmp_path):
    shutil.copytree(G1, tmp_path / "G1/case")
    srv = build_server(DOMAIN, tmp_path)
    app = srv.streamable_http_app()
    client = TestClient(app)
    assert client.post("/api/active-case", json={"case": "G1/case"}).status_code == 200
    srv.run_state.starting = True
    # Loading a new case without force is also blocked while starting
    assert client.post("/api/active-case", json={"case": "G1/case"}).status_code == 409
    r = client.post("/api/start-review", json={"agent": "msme-review"})
    assert r.status_code == 409
    assert "already starting" in r.json()["error"]


def test_start_review_handles_trueforge_sse_stream_cleanly(tmp_path, monkeypatch):
    """TrueForge /turns returns text/event-stream; successful SSE turns must NOT set start_error."""
    import threading
    import time
    from http.server import BaseHTTPRequestHandler, HTTPServer

    import harness.app_api as app_api

    mode = {"fail": False}

    class FakeTF(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):  # noqa: N802
            _ = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.path == "/api/v1/sessions":
                raw = json.dumps({"data": {"id": "sess-sse-1"}}).encode()
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if self.path.endswith("/turns"):
                sse = (
                    'event: turn.error\ndata: {"type":"turn.error","state":{"error":"upstream timeout"}}\n\n'
                    if mode["fail"]
                    else 'event: turn.done\ndata: {"type":"turn.done","state":{"status":"done"}}\n\n'
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(sse)))
                self.end_headers()
                self.wfile.write(sse)
                return
            self.send_response(404)
            self.end_headers()

    tf = HTTPServer(("127.0.0.1", 0), FakeTF)
    threading.Thread(target=tf.serve_forever, daemon=True).start()
    monkeypatch.setattr(app_api, "TRUEFORGE", f"http://127.0.0.1:{tf.server_port}")
    try:
        shutil.copytree(G1, tmp_path / "G1/case")
        srv = build_server(DOMAIN, tmp_path)
        client = TestClient(srv.streamable_http_app())
        assert client.post("/api/active-case", json={"case": "G1/case"}).status_code == 200
        res = client.post("/api/start-review", json={"agent": "msme-review"})
        assert res.status_code == 200 and res.json()["session_id"] == "sess-sse-1"
        for _ in range(40):
            if not srv.run_state.starting:
                break
            time.sleep(0.05)
        state = client.get("/api/run").json()
        assert state["starting"] is False
        assert state["start_error"] is None

        # Now verify SSE turn.error IS surfaced cleanly in /api/run
        mode["fail"] = True
        assert client.post("/api/active-case", json={"case": "G1/case", "force": True}).status_code == 200
        assert client.post("/api/start-review", json={"agent": "msme-review"}).status_code == 200
        for _ in range(40):
            if not srv.run_state.starting:
                break
            time.sleep(0.05)
        state2 = client.get("/api/run").json()
        assert state2["starting"] is False
        assert "upstream timeout" in (state2["start_error"] or "")
    finally:
        tf.shutdown()


def test_tally_ssrf_blocks_ipv4_mapped_ipv6_and_redirects():
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from harness.workspace.tally import TallyClient

    with pytest.raises(TallyError):
        validate_tally_url("http://[::ffff:169.254.169.254]/latest/meta-data/")

    class Redirector(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):  # noqa: N802
            _ = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
            self.end_headers()

    srv = HTTPServer(("127.0.0.1", 0), Redirector)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        client = TallyClient(f"http://127.0.0.1:{srv.server_port}")
        with pytest.raises(TallyError, match="redirect"):
            client.post("<ENVELOPE><TALLYREQUEST>Export</TALLYREQUEST></ENVELOPE>")
    finally:
        srv.shutdown()


def test_app_api_input_validation_nosniff_and_csv_formula_guard(tmp_path):
    from harness.app_api import _csv_safe

    assert _csv_safe("=HYPERLINK(\"http://evil\")") == "'=HYPERLINK(\"http://evil\")"
    assert _csv_safe("+1+1") == "'+1+1"
    assert _csv_safe("-cmd") == "'-cmd"
    assert _csv_safe("@SUM(A1)") == "'@SUM(A1)"
    assert _csv_safe(180000) == 180000
    assert _csv_safe("Shree Ganesh Castings") == "Shree Ganesh Castings"

    shutil.copytree(G1, tmp_path / "G1/case")
    srv = build_server(DOMAIN, tmp_path)
    client = TestClient(srv.streamable_http_app())
    assert client.post("/api/active-case", content=b"{bad json",
                       headers={"Content-Type": "application/json"}).status_code == 400
    assert client.post("/api/start-review", content=b"{bad json",
                       headers={"Content-Type": "application/json"}).status_code == 400
    assert client.get("/api/runs?limit=notanumber").status_code == 400
    assert client.post("/api/active-case", json={"case": "G1/case"}).status_code == 200
    doc_resp = client.get("/api/doc?path=documents/UDYAM_V01.pdf")
    assert doc_resp.status_code == 200
    assert doc_resp.headers.get("x-content-type-options") == "nosniff"
