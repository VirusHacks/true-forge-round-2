"""Tests for the smart read-only TallyPrime / Windows server connector and REST routes."""

from __future__ import annotations

import json
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from harness.mcp.server import build_server
from harness.workspace import fake_tally, store, tally

DOMAIN = Path(__file__).resolve().parents[1] / "domains" / "msme_43bh" / "domain.yaml"


def _serve(handler_cls: type[BaseHTTPRequestHandler]):
    srv = HTTPServer(("127.0.0.1", 0), handler_cls)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv


def test_readonly_guard_blocks_all_mutating_xml():
    cli = tally.TallyClient("http://127.0.0.1:9000")
    for bad in (
        "<ENVELOPE><HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER></ENVELOPE>",
        "<ENVELOPE><HEADER><TALLYREQUEST>Export</TALLYREQUEST></HEADER><BODY><IMPORTDATA/></BODY></ENVELOPE>",
        '<ENVELOPE><HEADER><TALLYREQUEST>Export</TALLYREQUEST></HEADER><VOUCHER ACTION="Create"/></ENVELOPE>',
        '<ENVELOPE><HEADER><TALLYREQUEST>Export</TALLYREQUEST></HEADER><VOUCHER ACTION="Delete"/></ENVELOPE>',
    ):
        with pytest.raises(tally.TallyError, match="only read-only Export"):
            cli.post(bad)


def test_url_validation_allows_tunnel_paths_and_blocks_ssrf():
    assert tally.validate_tally_url("https://demo.ngrok-free.app/tally/") == "https://demo.ngrok-free.app/tally/"
    assert tally.validate_tally_url("http://192.168.1.42:9000/export") == "http://192.168.1.42:9000/export"
    assert tally.validate_tally_url("http://127.0.0.1:9000/") == "http://127.0.0.1:9000"
    for bad in (
        "https://demo.ngrok-free.app/tally?token=1",
        "http://user:pass@192.168.1.42:9000",
        "http://169.254.169.254/latest/meta-data",
        "http://127.0.0.1:8765/api/health",
    ):
        with pytest.raises(tally.TallyError):
            tally.validate_tally_url(bad)


def test_iso_parses_live_tally_date_formats():
    assert tally.iso("20250401") == "2025-04-01"
    assert tally.iso("1-Apr-2025") == "2025-04-01"
    assert tally.iso("15-Dec-26") == "2026-12-15"
    assert tally.iso("01/04/2025") == "2025-04-01"
    assert tally.iso("2025-04-01") == "2025-04-01"


def test_smart_fetch_falls_back_to_tdl_vouchers_and_auto_books_window():
    """Simulates a live Windows TallyPrime whose DayBook returns LINEERROR and whose books are in FY 2024-25."""
    ledgers = fake_tally.ledgers_xml([
        {"name": "Apex Precision Works", "parent": "Sundry Creditors", "guid": "L1",
         "gstin": "27AAACA1234A1Z5", "udyam": "UDYAM-MH-18-0012345", "msme_type": "Micro"},
    ])
    vouchers_2425 = fake_tally.daybook_xml([
        {"type": "Purchase", "number": "PUR-1", "date": "2024-11-10", "party": "Apex Precision Works",
         "guid": "V-2425-1", "reference": "APX-001", "reference_date": "2024-11-08",
         "entries": [
             {"ledger": "Apex Precision Works", "amount": 118000.0, "party": True,
              "bills": [{"name": "APX-001", "type": "New Ref", "amount": 118000.0}]},
             {"ledger": "Purchase Accounts", "amount": -100000.0},
             {"ledger": "Input IGST", "amount": -18000.0},
         ]},
    ])
    companies_xml = fake_tally.envelope(
        '<COLLECTION><COMPANY NAME="Acme Motors Pvt Ltd"><NAME>Acme Motors Pvt Ltd</NAME>'
        "<STARTINGFROM>20240401</STARTINGFROM><BOOKSFROM>20240401</BOOKSFROM>"
        "<LASTVOUCHERDATE>20250331</LASTVOUCHERDATE></COMPANY></COLLECTION>"
    )
    seen_headers: list[dict] = []

    class LiveTallyHandler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):  # noqa: N802
            seen_headers.append(dict(self.headers))
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
            if "CloseDeskCompanies" in body:
                reply = companies_xml
            elif "CloseDeskLedgers" in body:
                reply = ledgers
            elif "<ID>DayBook</ID>" in body:
                reply = fake_tally.envelope("<LINEERROR>DayBook not available</LINEERROR>")
            elif "CloseDeskVouchers" in body:
                # Only return vouchers when the 2024-25 window is requested
                reply = vouchers_2425 if "20240401" in body else fake_tally.envelope("")
            else:
                reply = fake_tally.envelope("<LINEERROR>unknown</LINEERROR>")
            data = reply.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/xml")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    srv = _serve(LiveTallyHandler)
    try:
        cli = tally.TallyClient(f"http://127.0.0.1:{srv.server_port}")
        res = cli.probe(tally.load_config(), date(2026, 4, 1), date(2026, 12, 16), auto_window=True)
        assert res["ok"] is True
        assert res["read_only"] is True
        assert res["company"] == "Acme Motors Pvt Ltd"
        assert res["voucher_method"] == "CloseDeskVouchers"
        assert res["window"] == {"start": "2024-04-01", "end": "2025-03-31"}
        assert res["counts"]["suppliers"] == 1
        assert res["counts"]["suppliers_with_msme"] == 1
        assert res["counts"]["purchases"] == 1
        assert any({k.lower(): v for k, v in h.items()}.get("ngrok-skip-browser-warning") == "1" for h in seen_headers)
    finally:
        srv.shutdown()


def test_html_tunnel_interstitial_gives_clear_error():
    class HtmlHandler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):  # noqa: N802
            _ = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            body = b"<!DOCTYPE html><html><body>Tunnel offline</body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = _serve(HtmlHandler)
    try:
        cli = tally.TallyClient(f"http://127.0.0.1:{srv.server_port}")
        with pytest.raises(tally.TallyError, match="HTML page"):
            cli.probe(tally.load_config(), date(2026, 4, 1), date(2026, 12, 16))
    finally:
        srv.shutdown()


def test_windows_readonly_json_proxy_get_fallback():
    payload = {
        "company": "Zenith Proxy Books",
        "ledgers": [
            {"name": "Delta Springs", "parent": "Sundry Creditors", "gstin": "27AAACD1111A1Z5",
             "udyam_number": "UDYAM-MH-18-0099999", "msme_type": "Small"},
        ],
        "vouchers": [
            {"guid": "J-1", "type": "Purchase", "number": "P-101", "date": "2026-10-05",
             "party": "Delta Springs", "reference": "DS-101", "taxable_amount": 55000},
        ],
    }

    class JsonProxyHandler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):  # noqa: N802
            _ = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            self.send_response(405)
            self.end_headers()

        def do_GET(self):  # noqa: N802
            body = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = _serve(JsonProxyHandler)
    try:
        cli = tally.TallyClient(f"http://127.0.0.1:{srv.server_port}/tally")
        res = cli.probe(tally.load_config(), date(2026, 4, 1), date(2026, 12, 16))
        assert res["mode"] == "http_json"
        assert res["read_only"] is True
        assert res["company"] == "Zenith Proxy Books"
        assert res["counts"]["suppliers"] == 1
        assert res["counts"]["purchases"] == 1
    finally:
        srv.shutdown()


def test_windows_shared_folder_html_index_and_trailing_slash_redirect():
    """Simulates a read-only openfolder Windows share with 308 trailing-slash redirect and cross-origin link guard."""
    ledgers = fake_tally.ledgers_xml([
        {"name": "Precision Bearings Works", "parent": "Sundry Creditors", "guid": "L1",
         "gstin": "27AABCP4444D1Z4", "udyam": "UDYAM-MH-26-0040004", "msme_type": "Small Enterprise"},
    ])
    daybook = fake_tally.daybook_xml([
        {"type": "Purchase", "number": "101", "date": "2026-11-05", "party": "Precision Bearings Works",
         "guid": "V-101", "reference": "PBW/2211", "reference_date": "2026-11-03",
         "entries": [
             {"ledger": "Precision Bearings Works", "amount": 118000.0, "party": True,
              "bills": [{"name": "PBW/2211", "type": "New Ref", "amount": 118000.0}]},
             {"ledger": "Purchase", "amount": -100000.0},
             {"ledger": "Input IGST", "amount": -18000.0},
         ]},
    ])
    html = (
        "<!doctype html><html><body>"
        '<a href="/share/tok123/daybook.xml">daybook.xml</a>'
        '<a href="/share/tok123/ledgers.xml">ledgers.xml</a>'
        '<a href="http://169.254.169.254/latest/meta-data/evil.xml">evil</a>'
        '<a href="/other/outside.xml">outside</a>'
        "</body></html>"
    )

    class OpenFolderHandler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):  # noqa: N802
            if self.path == "/share/tok123":
                # Werkzeug-style 308 pointing at loopback; client must retry original host + "/" instead
                self.send_response(308)
                self.send_header("Location", "http://127.0.0.1/share/tok123/")
                self.end_headers()
                return
            body = (
                html if self.path == "/share/tok123/"
                else daybook if self.path == "/share/tok123/daybook.xml"
                else ledgers if self.path == "/share/tok123/ledgers.xml"
                else ""
            )
            if not body:
                self.send_response(404)
                self.end_headers()
                return
            data = body.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html" if self.path.endswith("/") else "text/xml")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    srv = _serve(OpenFolderHandler)
    try:
        cli = tally.TallyClient(f"http://127.0.0.1:{srv.server_port}/share/tok123")
        res = cli.probe(tally.load_config(), date(2026, 4, 1), date(2026, 12, 16))
        assert res["ok"] is True
        assert res["mode"] == "shared_folder"
        assert res["read_only"] is True
        assert res["files"] == ["daybook.xml", "ledgers.xml"]
        assert res["counts"]["suppliers"] == 1
        assert res["counts"]["purchases"] == 1
    finally:
        srv.shutdown()


def test_api_tally_probe_and_adhoc_sync_save_connection(tmp_path, monkeypatch):
    monkeypatch.setenv("HARNESS_WORKSPACES_DIR", str(tmp_path / "workspaces"))
    ws = store.create("Windows Client Co")
    # Prepare sample Tally XML folder
    tally_dir = tmp_path / "tally"
    tally_dir.mkdir()
    (tally_dir / "ledgers.xml").write_text(fake_tally.ledgers_xml([
        {"name": "Kiran Castings", "parent": "Sundry Creditors", "guid": "LG-1",
         "gstin": "27AAACK1111A1Z5", "udyam": "UDYAM-MH-18-0055555", "msme_type": "Micro"},
    ]))
    (tally_dir / "daybook.xml").write_text(fake_tally.daybook_xml([
        {"type": "Purchase", "number": "P-50", "date": "2026-10-15", "party": "Kiran Castings",
         "guid": "VG-50", "reference": "KC-50", "reference_date": "2026-10-15",
         "entries": [
             {"ledger": "Kiran Castings", "amount": 59000.0, "party": True,
              "bills": [{"name": "KC-50", "type": "New Ref", "amount": 59000.0}]},
             {"ledger": "Purchase Accounts", "amount": -50000.0},
             {"ledger": "Input CGST", "amount": -4500.0},
             {"ledger": "Input SGST", "amount": -4500.0},
         ]},
    ]))

    srv = fake_tally.serve(tally_dir, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}"
        mcp = build_server(DOMAIN, tmp_path / "cases")
        app = TestClient(mcp.streamable_http_app())

        # 1. Probe works even before Tally is enabled in settings, and modifies nothing
        pr = app.post(f"/api/clients/{ws.id}/tally/probe", json={"url": url})
        assert pr.status_code == 200, pr.text
        pdata = pr.json()
        assert pdata["ok"] is True
        assert pdata["read_only"] is True
        assert pdata["counts"]["suppliers"] == 1
        assert pdata["counts"]["purchases"] == 1
        assert store.get(ws.id).table("ledger.csv") == []

        # 2. Extract directly with ad-hoc URL + save_connection=True
        sr = app.post(f"/api/clients/{ws.id}/tally/sync", json={"url": url, "save_connection": True})
        assert sr.status_code == 200, sr.text
        sdata = sr.json()
        assert sdata["status"] in ("added", "needs_attention")
        assert sdata["meta"]["read_only"] is True

        reloaded = store.get(ws.id)
        assert reloaded.settings["tally"]["enabled"] is True
        assert reloaded.settings["tally"]["url"] == url
        assert len(reloaded.table("vendor_master.csv")) == 1
        assert len(reloaded.table("ledger.csv")) == 1
        assert reloaded.table("ledger.csv")[0]["amount"] == "50000"
    finally:
        srv.shutdown()
