"""TrueForge Vision OCR tests: scanned PDFs, image uploads, SHA-256 caching, fail-closed safety, and routing."""

from __future__ import annotations

import asyncio
import json
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image, ImageDraw
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from harness.ingest import ocr
from harness.mcp.server import build_server
from harness.router.difficulty import entity_profile
from harness.router.policy import decide

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = ROOT / "domains/msme_43bh/domain.yaml"
G1 = ROOT / "cases/samples/G1"


def make_scanned_pdf(pdf_path: Path, img_path: Path, lines: list[str]) -> None:
    """Create a real image-only scanned PDF (embedded PNG, zero selectable text layer)."""
    im = Image.new("RGB", (900, 500), "white")
    draw = ImageDraw.Draw(im)
    y = 30
    for line in lines:
        draw.text((30, y), line, fill="black")
        y += 32
    im.save(img_path, format="PNG")
    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    c.drawImage(str(img_path), 40, 350, width=500, height=280)
    c.showPage()
    c.save()


def _fake_trueforge(transcript: str, status: str = "done") -> tuple[ThreadingHTTPServer, list[dict]]:
    seen: list[dict] = []

    class TF(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, code: int, obj: dict) -> None:
            raw = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):  # noqa: N802
            if self.path == "/healthz":
                return self._json(200, {"ok": True})
            return self._json(404, {})

        def do_POST(self):  # noqa: N802
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            seen.append({"path": self.path, "body": body})
            if self.path == "/api/v1/sessions":
                return self._json(200, {"data": {"id": "sess-ocr-001"}})
            if self.path == "/api/v1/sessions/sess-ocr-001/turns":
                return self._json(200, {"data": {
                    "id": "turn-ocr-001",
                    "state": {
                        "status": status,
                        "output": {"content": transcript},
                        "metrics": {"total_cost_in_usd": 0.0012},
                    },
                }})
            return self._json(404, {})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), TF)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, seen


def _call(server, tool: str, **args) -> str:
    res = asyncio.run(server.call_tool(tool, args))
    return "".join(getattr(c, "text", "") for c in res.content)


def test_scanned_udyam_pdf_transcribed_through_trueforge_and_cached(tmp_path, monkeypatch):
    case_root = tmp_path / "cases"
    shutil.copytree(G1, case_root / "G1")
    cert_lines = [
        "UDYAM REGISTRATION CERTIFICATE",
        "UDYAM REGISTRATION NUMBER: UDYAM-MH-26-0010001",
        "NAME OF ENTERPRISE: Shree Ganesh Castings",
        "TYPE OF ENTERPRISE: Micro",
        "MAJOR ACTIVITY: Manufacturing",
        "DATE OF UDYAM REGISTRATION: 10/04/2021",
        "NIC 2008 CODE(S): 25910",
    ]
    scan_pdf = case_root / "G1/case/documents/UDYAM_V01.pdf"
    make_scanned_pdf(scan_pdf, tmp_path / "scan.png", cert_lines)
    assert ocr.has_embedded_images(scan_pdf) is True

    tf, seen = _fake_trueforge("\n".join(cert_lines))
    monkeypatch.setenv("TRUEFORGE_BASE_URL", f"http://127.0.0.1:{tf.server_port}")
    monkeypatch.setenv("HARNESS_OCR_CACHE_DIR", str(tmp_path / "ocr_cache"))
    monkeypatch.setenv("HARNESS_OCR", "auto")
    try:
        server = build_server(DOMAIN, case_root)
        started = json.loads(server.open_case("G1/case"))
        # Every model call went through TrueForge's native multimodal FileContentPart
        assert any(r["path"].endswith("/turns") for r in seen)
        turn_req = next(r["body"] for r in seen if r["path"].endswith("/turns"))
        parts = turn_req["input"][0]["content"]
        assert any(p.get("type") == "file" and p.get("data", "").startswith("data:image/png;base64,") for p in parts)

        # Transcribed Udyam PDF resolves V01 accurately (₹1,80,000 disallowed, 0 held) AND flags SCANNED_DOCUMENT
        assert started["provisional_result"]["disallowed_total"] == 180_000
        assert started["timings_ms"]["ocr_docs"] == 1
        assert any(f.startswith("SCANNED_DOCUMENT:") for f in started["flagged_for_investigation"].get("V01", []))

        pack = _call(server, "get_context_pack", entity_id="V01")
        assert "[Vision OCR: session sess-ocr-001]" in pack
        assert "UDYAM-MH-26-0010001" in pack

        # Second load hits SHA-256 disk cache: zero additional TrueForge calls even when TrueForge is shut down!
        calls_before = len(seen)
        tf.shutdown()
        server2 = build_server(DOMAIN, case_root)
        started2 = json.loads(server2.open_case("G1/case"))
        assert started2["provisional_result"]["disallowed_total"] == 180_000
        assert len(seen) == calls_before
    finally:
        tf.shutdown()


def test_illegible_scan_fails_closed_as_missing_certificate(tmp_path, monkeypatch):
    case_root = tmp_path / "cases"
    shutil.copytree(G1, case_root / "G1")
    scan_pdf = case_root / "G1/case/documents/UDYAM_V01.pdf"
    make_scanned_pdf(scan_pdf, tmp_path / "blur.png", ["..."])

    tf, _ = _fake_trueforge("[[ILLEGIBLE]]")
    monkeypatch.setenv("TRUEFORGE_BASE_URL", f"http://127.0.0.1:{tf.server_port}")
    monkeypatch.setenv("HARNESS_OCR_CACHE_DIR", str(tmp_path / "ocr_cache"))
    monkeypatch.setenv("HARNESS_OCR", "auto")
    try:
        server = build_server(DOMAIN, case_root)
        started = json.loads(server.open_case("G1/case"))
        assert any("MISSING_CERTIFICATE" in f for f in started["flagged_for_investigation"]["V01"])
        assert started["provisional_result"]["disallowed_total"] == 0   # V01 safely held, never guessed
    finally:
        tf.shutdown()


def test_image_upload_in_documents_folder_works(tmp_path, monkeypatch):
    case_root = tmp_path / "cases"
    shutil.copytree(G1, case_root / "G1")
    (case_root / "G1/case/documents/UDYAM_V01.pdf").unlink()
    img_path = case_root / "G1/case/documents/UDYAM_V01.png"
    cert_lines = [
        "UDYAM REGISTRATION CERTIFICATE",
        "UDYAM REGISTRATION NUMBER: UDYAM-MH-26-0010001",
        "NAME OF ENTERPRISE: Shree Ganesh Castings",
        "TYPE OF ENTERPRISE: Micro",
        "DATE OF UDYAM REGISTRATION: 10/04/2021",
        "NIC 2008 CODE(S): 25910",
    ]
    make_scanned_pdf(tmp_path / "unused.pdf", img_path, cert_lines)
    monkeypatch.setenv("HARNESS_OCR_CACHE_DIR", str(tmp_path / "ocr_cache"))
    monkeypatch.setenv("HARNESS_OCR", "cache_only")
    ocr.seed_cache(img_path, ["\n".join(cert_lines)], session_id="sess-img-1")

    server = build_server(DOMAIN, case_root)
    started = json.loads(server.open_case("G1/case"))
    assert started["provisional_result"]["disallowed_total"] == 180_000
    assert started["timings_ms"]["images"] == 1
    assert started["timings_ms"]["ocr_docs"] == 1


def test_scanned_document_flag_routes_to_vision_tier():
    import yaml
    dom = yaml.safe_load(DOMAIN.read_text())["routing"]
    cfg = yaml.safe_load((ROOT / "config/router.yaml").read_text())
    prof = entity_profile(["SCANNED_DOCUMENT: documents/UDYAM_V01.pdf"], dom, {"amount": 180_000, "share": 0.1})
    assert prof["risk_class"] == "ocr_vision" and prof["requires_vision"] is True
    d = decide(
        {"model": "harness-router", "messages": [{"role": "user", "content": "Investigate V01"}]},
        cfg["ladder"], {"bands": {"0": 0, "1": 0, "2": 0}, "main": 0}, {"entities": {"V01": prof}}, cfg,
    )
    assert d.model == "claude-haiku-5-5" and d.requires_vision is True


def test_ocr_provider_failover_from_errored_primary_to_inline_fallback(tmp_path, monkeypatch):
    """When primary msme-ocr fails (e.g. expired Gemini key), ocr_bytes fails over inside TrueForge to inline spec."""
    calls: list[dict] = []

    class FailoverTF(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code: int, obj: dict):
            raw = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):  # noqa: N802
            if self.path == "/healthz":
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"ok")
                return
            self._send(404, {})

        def do_POST(self):  # noqa: N802
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            calls.append({"path": self.path, "body": body})
            if self.path == "/api/v1/sessions":
                is_primary = "name" in (body.get("agent") or {})
                return self._send(201, {"data": {"id": "sess-primary" if is_primary else "sess-fallback"}})
            if self.path == "/api/v1/sessions/sess-primary/turns":
                return self._send(200, {"data": {"id": "t1", "state": {"status": "error"}}})
            if self.path == "/api/v1/sessions/sess-fallback/turns":
                return self._send(200, {"data": {"id": "t2", "state": {
                    "status": "done",
                    "output": {"content": "UDYAM-MH-26-0010001\nMicro",
                               "model": {"name": "truefoundry/claude-haiku-5-5"}},
                    "metrics": {"total_cost_in_usd": 0.001},
                }}})
            return self._send(404, {})

    tf = ThreadingHTTPServer(("127.0.0.1", 0), FailoverTF)
    threading.Thread(target=tf.serve_forever, daemon=True).start()
    monkeypatch.setenv("TRUEFORGE_BASE_URL", f"http://127.0.0.1:{tf.server_port}")
    monkeypatch.setenv("HARNESS_OCR_CACHE_DIR", str(tmp_path / "ocr_cache"))
    monkeypatch.setenv("HARNESS_OCR", "auto")
    try:
        img = tmp_path / "cert.png"
        make_scanned_pdf(tmp_path / "unused.pdf", img, ["UDYAM-MH-26-0010001"])
        res = ocr.ocr_file(img)
        assert res is not None
        assert res["session_id"] == "sess-fallback"
        assert res["model"] == "truefoundry/claude-haiku-5-5"
        assert "UDYAM-MH-26-0010001" in res["pages"][0]
    finally:
        tf.shutdown()


def test_ocr_normalizes_oversized_image():
    import io

    from PIL import Image

    im = Image.new("RGB", (3200, 2400), color=(255, 255, 255))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    # Force normalization path by passing bytes exceeding threshold via monkeypatch-free direct helper check
    raw = buf.getvalue()
    orig_limit = ocr.MAX_PART_BYTES
    ocr.MAX_PART_BYTES = 10
    try:
        out, mime = ocr._normalize_image_bytes(raw, "image/png")
        assert mime == "image/jpeg"
        resized = Image.open(io.BytesIO(out))
        assert max(resized.size) <= ocr.MAX_IMAGE_EDGE
    finally:
        ocr.MAX_PART_BYTES = orig_limit
