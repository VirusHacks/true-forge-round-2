"""REST API and ZIP upload safety tests for harness/app_api.py."""

import io
import shutil
import zipfile
from pathlib import Path

from starlette.testclient import TestClient

from harness.mcp.server import build_server

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = ROOT / "domains/msme_43bh/domain.yaml"
G1 = ROOT / "cases/samples/G1/case"


def _zip_dir(src: Path, prefix: str = "") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for p in sorted(src.rglob("*")):
            if p.is_file():
                rel = p.relative_to(src)
                z.write(p, f"{prefix}{rel}" if prefix else str(rel))
    return buf.getvalue()


def test_flat_and_nested_zip_uploads_both_succeed(tmp_path):
    srv = build_server(DOMAIN, tmp_path)
    with TestClient(srv.streamable_http_app()) as http:
        flat = http.post("/api/cases/upload", files={"file": ("flat.zip", _zip_dir(G1), "application/zip")})
        assert flat.status_code == 200, flat.text
        assert flat.json()["fatal"] == []

        nested = http.post("/api/cases/upload",
                           files={"file": ("nested.zip", _zip_dir(G1, "judge_case/case/"), "application/zip")})
        assert nested.status_code == 200, nested.text
        assert nested.json()["fatal"] == []


def test_zip_path_traversal_is_refused(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../escape.txt", "pwned")
    srv = build_server(DOMAIN, tmp_path)
    with TestClient(srv.streamable_http_app()) as http:
        r = http.post("/api/cases/upload", files={"file": ("evil.zip", buf.getvalue(), "application/zip")})
        assert r.status_code == 400 and "unsafe path" in r.json()["error"]


def test_describe_counts_lowercase_and_spaced_invoices(tmp_path):
    dst = tmp_path / "samples" / "G1" / "case"
    shutil.copytree(G1, dst)
    ledger = dst / "ledger.csv"
    ledger.write_text(ledger.read_text().replace(",INVOICE,", " , invoice , "))
    srv = build_server(DOMAIN, tmp_path)
    with TestClient(srv.streamable_http_app()) as http:
        cases = http.get("/api/cases").json()
        assert len(cases) == 1 and cases[0]["invoices"] == 5


def test_past_reviews_report_export_trace_and_doc():
    """A verified review can be reopened from its run folder: report, CSV export, lineage and source documents."""
    import asyncio
    import json

    srv = build_server(DOMAIN, ROOT / "cases")
    start = json.loads(srv.open_case("samples/G2/case"))

    def call(name, **args):
        return "".join(getattr(c, "text", "") for c in asyncio.run(srv.call_tool(name, args)).content)

    for vid in start["flagged_for_investigation"]:
        pack = call("get_context_pack", entity_id=vid)
        draft = pack.split("## Draft facts from the first pass (check and correct)\n")[1].split("\n\n## Flags")[0]
        call("record_facts", entity_id=vid, facts_json=draft)
    call("compute_review")
    verified = json.loads(call("verify_findings"))
    call("release_payment_batch", findings_hash=verified["findings_hash"])
    rid = Path(verified["result_file"]).parent.name
    with TestClient(srv.streamable_http_app()) as http:
        runs = http.get("/api/runs?limit=5").json()
        assert runs[0]["id"] == rid and runs[0]["stage"] == "released" and "release_payment_batch" in runs[0]["actions"]
        rep = http.get(f"/api/report?run={rid}").json()
        assert rep["ui"]["card"]["kpis"] and rep["entities"] and rep["ledger"][0]["action"] == "release_payment_batch"
        csv_text = http.get(f"/api/export?run={rid}").text
        lines = csv_text.splitlines()
        assert lines[0].startswith("invoice_no") and len(lines) == 1 + len(rep["result"]["invoices"])
        inv = rep["result"]["invoices"][0]["invoice_no"]
        assert http.get(f"/api/trace?run={rid}&id={inv}").json()["record"] == inv
        assert http.get(f"/api/doc?run={rid}&path=vendor_master.csv").status_code == 200
        assert http.get("/api/report?run=../../etc").status_code == 404           # no path tricks
        assert http.get(f"/api/doc?run={rid}&path=../../pyproject.toml").status_code == 404
