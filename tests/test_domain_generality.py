"""Proof-of-force modularity tests: the harness generalizes to a completely different finance domain
(Trade Finance Letter-of-Credit Discrepancy Review) with zero changes to harness/.
"""

from __future__ import annotations

import asyncio
import json
import sys
import types
from pathlib import Path

import pytest
import yaml

from harness.mcp.server import build_server
from harness.plugin_api import DomainPlugin, validate_domain_spec, validate_plugin
from harness.verify.grounding import check_citation

ROOT = Path(__file__).resolve().parents[1]


def _make_minimal_pdf(path: Path, lines: list[str]) -> None:
    """Write a valid single-page text PDF using reportlab (already in repo deps)."""
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path))
    y = 750
    for ln in lines:
        c.drawString(50, y, ln)
        y -= 18
    c.save()


def _build_lc_plugin() -> types.ModuleType:
    """A self-contained ~55-line Trade Finance LC Discrepancy plugin proving zero MSME coupling."""
    mod = types.ModuleType("test_lc_discrepancy_plugin")
    mod.FACT_SCHEMA = '{"bl_date": "YYYY-MM-DD", "cite": [{"doc_id": str, "page": int, "quote": str}]}'

    def draft(graph, entity: str) -> dict:
        return {"facts": {"lc_id": entity, "bl_date": None, "cite": []}, "flags": ["verify_bl_date"]}

    def validate_facts(case, entity: str, facts: dict, graph=None) -> list[str]:
        errs: list[str] = []
        if not facts.get("bl_date"):
            errs.append("bl_date is required")
        for c in facts.get("cite", []):
            if (p := check_citation(case, c)) is not None:
                errs.append(p)
        return errs

    def compute(case, facts: dict[str, dict], anomalies=None) -> tuple[dict, dict]:
        records = []
        for s in case.table("shipments.csv"):
            lc_id = s["lc_id"]
            lc = next(r for r in case.table("lc_master.csv") if r["lc_id"] == lc_id)
            f = facts.get(lc_id) or {}
            bl_date = f.get("bl_date")
            if not bl_date:
                status, reason = "HELD", "MISSING_BL_DATE"
            elif bl_date <= lc["latest_ship_date"]:
                status, reason = "COMPLIANT", ""
            else:
                status, reason = "DISCREPANT", "LATE_SHIPMENT"
            records.append({
                "shipment_id": s["shipment_id"],
                "lc_id": lc_id,
                "amount_usd": int(s["amount_usd"]),
                "status": status,
                "reason": reason,
                "citations": list(f.get("cite") or []),
            })
        discrepant_total = sum(r["amount_usd"] for r in records if r["status"] == "DISCREPANT")
        result = {"records": records, "discrepant_total_usd": discrepant_total}
        summary = {"discrepant_total_usd": discrepant_total, "shipments": len(records)}
        return summary, result

    def statuses(result: dict) -> dict[str, str]:
        return {r["shipment_id"]: r["status"] for r in result["records"]}

    def action_batch(result: dict) -> dict:
        items = [r for r in result["records"] if r["status"] == "DISCREPANT"]
        return {
            "action": "issue_discrepancy_notice",
            "items": items,
            "total": sum(i["amount_usd"] for i in items),
            "ucp600_notice": {"article": "UCP 600 Art. 16", "discrepant_shipments": len(items)},
        }

    mod.draft = draft
    mod.validate_facts = validate_facts
    mod.compute = compute
    mod.statuses = statuses
    mod.action_batch = action_batch
    return mod


def _call(server, tool: str, args: dict | None = None) -> str:
    res = asyncio.run(server.call_tool(tool, args or {}))
    blocks = res.content if hasattr(res, "content") else (res[0] if isinstance(res, tuple) else res)
    return blocks[0].text


def test_harness_runs_second_domain_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    plugin = _build_lc_plugin()
    assert isinstance(plugin, DomainPlugin)
    monkeypatch.setitem(sys.modules, plugin.__name__, plugin)

    domain_yaml = tmp_path / "lc_domain.yaml"
    domain_yaml.write_text(yaml.safe_dump({
        "name": "lc_discrepancy",
        "title": "Trade Finance LC Discrepancy Review (UCP 600)",
        "entity": "lc",
        "plugin": plugin.__name__,
        "default_instruction": "Run the UCP 600 LC discrepancy review.",
        "agents": ["lc-review"],
        "input": {
            "config_file": "case.yaml",
            "config_required": ["case_id", "as_of"],
            "required_dirs": ["documents", "correspondence"],
            "tables": {
                "lc_master.csv": {
                    "key": "lc_id",
                    "columns": ["lc_id", "beneficiary", "latest_ship_date"],
                    "dates": ["latest_ship_date"],
                },
                "shipments.csv": {
                    "key": "shipment_id",
                    "columns": ["shipment_id", "lc_id", "amount_usd"],
                    "positive_ints": ["amount_usd"],
                },
            },
            "documents": {"extensions": [".pdf"], "require_text": True},
            "correspondence": {"extensions": [".txt"], "headers": ["From", "To", "Date", "Subject"]},
        },
        "graph": {
            "entity_table": "lc_master.csv",
            "entity_key": "lc_id",
            "identifiers": [
                {"table": "lc_master.csv", "column": "lc_id"},
                {"table": "shipments.csv", "column": "shipment_id", "entity_column": "lc_id",
                 "record_column": "shipment_id"},
            ],
        },
        "pack": {
            "budget_chars": 8000,
            "header_columns": ["lc_id", "beneficiary", "latest_ship_date"],
            "records": {
                "label": "shipments",
                "table": "shipments.csv",
                "where": {},
                "id_column": "shipment_id",
                "entity_column": "lc_id",
                "columns": ["amount_usd"],
            },
            "documents": [{"name": "Bill of Lading", "prefix": "BL_", "expected": True}],
            "communications": {
                "keywords": ["waiver", "discrepancy", "late", "shipment"],
                "window_anchor": "date",
                "window_days": 10,
                "window_label": "inside the presentation window",
                "top_k": 3,
            },
        },
    }))

    cases_root = tmp_path / "cases"
    case_dir = cases_root / "sample" / "case"
    (case_dir / "documents").mkdir(parents=True)
    (case_dir / "correspondence").mkdir(parents=True)
    (case_dir / "case.yaml").write_text(yaml.safe_dump({"case_id": "LC-TEST-01", "as_of": "2027-04-10"}))
    (case_dir / "lc_master.csv").write_text("lc_id,beneficiary,latest_ship_date\nLC-900,Apex Exports,2027-03-15\n")
    (case_dir / "shipments.csv").write_text("shipment_id,lc_id,amount_usd\nSHP-1,LC-900,250000\n")
    _make_minimal_pdf(
        case_dir / "documents" / "BL_LC-900.pdf",
        ["BILL OF LADING — LC-900", "Shipment: SHP-1", "On Board Date: 2027-03-22"],
    )
    (case_dir / "correspondence" / "mail_01.txt").write_text(
        "From: ops@bank.example\nTo: desk@buyer.example\nDate: 2027-03-25\n"
        "Subject: LC-900 SHP-1 presentation\n\nPlease note late shipment under LC-900.\n"
    )

    server = build_server(domain_yaml, cases_root)
    started = json.loads(server.open_case("sample/case"))
    assert started["entities"] == 1
    assert "LC-900" in started["flagged_for_investigation"]

    pack = _call(server, "get_context_pack", {"entity_id": "LC-900"})
    assert "On Board Date: 2027-03-22" in pack
    assert "inside the presentation window" not in pack or "LC-900" in pack

    # Bad quote is rejected by the generic grounding engine
    bad = _call(server, "record_facts", {
        "entity_id": "LC-900",
        "facts_json": json.dumps({
            "bl_date": "2027-03-22",
            "cite": [{"doc_id": "documents/BL_LC-900.pdf", "page": 1, "quote": "FABRICATED QUOTE"}],
        }),
    })
    assert bad.startswith("Rejected")

    # Grounded fact succeeds and flips SHP-1 from HELD -> DISCREPANT
    ok = json.loads(_call(server, "record_facts", {
        "entity_id": "LC-900",
        "facts_json": json.dumps({
            "bl_date": "2027-03-22",
            "cite": [{"doc_id": "documents/BL_LC-900.pdf", "page": 1, "quote": "On Board Date: 2027-03-22"}],
        }),
    }))
    assert ok["recorded"] == "LC-900"
    assert any("SHP-1: HELD → DISCREPANT" in c for c in ok["changes_from_first_pass"])

    comp = json.loads(_call(server, "compute_review"))
    assert comp["result"]["discrepant_total_usd"] == 250000
    assert comp["flagged_not_yet_recorded"] == []

    ver = json.loads(_call(server, "verify_findings"))
    assert ver["verified"] is True
    assert ver["proposed_action"]["ucp600_notice"]["article"] == "UCP 600 Art. 16"

    rel = json.loads(_call(server, "release_payment_batch", {"findings_hash": ver["findings_hash"]}))
    assert rel["released"] is True
    assert rel["total"] == 250000
    assert rel["ucp600_notice"]["discrepant_shipments"] == 1


def test_domain_spec_and_plugin_validators_fail_fast() -> None:
    with pytest.raises(ValueError, match="missing required top-level key"):
        validate_domain_spec({"name": "bad"})
    with pytest.raises(TypeError, match="missing required attributes"):
        validate_plugin(types.SimpleNamespace(FACT_SCHEMA="{}"), "bad_domain")


def test_harness_core_has_no_msme_domain_leaks() -> None:
    """Core harness modules must never hardcode MSME-specific schema keys or file names."""
    forbidden = ("disallowed_total", "tax_audit_schedule", "msme-review", "msme_43bh.plugin")
    core_files = [
        ROOT / "harness" / "mcp" / "server.py",
        ROOT / "harness" / "context" / "pack.py",
        ROOT / "harness" / "graph" / "store.py",
        ROOT / "harness" / "app_api.py",
        ROOT / "harness" / "plugin_api.py",
    ]
    leaks = []
    for path in core_files:
        text = path.read_text(encoding="utf-8")
        for token in forbidden:
            if token in text:
                leaks.append(f"{path.relative_to(ROOT)} contains {token!r}")
    assert not leaks, f"Domain leaks found in harness/: {leaks}"
