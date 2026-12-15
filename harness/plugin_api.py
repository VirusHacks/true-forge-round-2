"""Formal contract between the domain-agnostic harness and any domain plugin.

Every domain pack provides:
  1. A declarative ``domain.yaml`` validated by :func:`validate_domain_spec`.
  2. A Python plugin module implementing :class:`DomainPlugin`.

Helper functions here keep ``harness/mcp/server.py`` and ``harness/app_api.py`` completely free of
domain-specific field names while remaining backwards-compatible with minimal plugins.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from harness.graph.store import EvidenceGraph
from harness.ingest.reader import CaseData


@runtime_checkable
class DomainPlugin(Protocol):
    """Minimum interface every domain plugin must expose."""

    FACT_SCHEMA: str

    def draft(self, graph: EvidenceGraph, entity: str) -> dict: ...

    def validate_facts(
        self,
        case: CaseData,
        entity: str,
        facts: dict,
        graph: EvidenceGraph | None = None,
    ) -> list[str]: ...

    def compute(
        self,
        case: CaseData,
        facts: dict[str, dict],
        anomalies: dict | None = None,
    ) -> tuple[dict, dict]: ...

    def statuses(self, result: dict) -> dict[str, str]: ...

    def action_batch(self, result: dict) -> dict: ...


_REQUIRED_PLUGIN_ATTRS = ("FACT_SCHEMA", "draft", "validate_facts", "compute", "statuses", "action_batch")


def validate_domain_spec(domain: dict) -> None:
    """Fail fast if a domain.yaml is missing required top-level structure."""
    if not isinstance(domain, dict):
        raise ValueError("domain.yaml must be a YAML mapping")
    for key in ("name", "title", "entity", "plugin", "input", "graph", "pack"):
        if key not in domain:
            raise ValueError(f"domain.yaml is missing required top-level key '{key}'")
    inp = domain["input"]
    for key in ("config_file", "tables"):
        if key not in inp:
            raise ValueError(f"domain.yaml input section is missing '{key}'")
    g = domain["graph"]
    for key in ("entity_table", "entity_key", "identifiers"):
        if key not in g:
            raise ValueError(f"domain.yaml graph section is missing '{key}'")
    if g["entity_table"] not in inp["tables"]:
        raise ValueError(f"graph.entity_table {g['entity_table']!r} is not declared in input.tables")


def validate_plugin(plugin: Any, domain_name: str) -> None:
    """Verify a loaded plugin module implements the required DomainPlugin contract."""
    missing = [a for a in _REQUIRED_PLUGIN_ATTRS if not hasattr(plugin, a)]
    if missing:
        raise TypeError(f"Domain plugin for {domain_name!r} is missing required attributes: {missing}")


def plugin_records(plugin: Any, result: dict) -> list[dict]:
    """Return the list of assessed records from a compute() result dict."""
    if hasattr(plugin, "result_records"):
        return list(plugin.result_records(result))
    for key in ("records", "invoices", "items"):
        if isinstance(result.get(key), list):
            return result[key]
    return []


def plugin_record_id(plugin: Any, rec: dict, domain: dict) -> str:
    """Return the stable record identifier for one assessed record."""
    if hasattr(plugin, "record_id"):
        return str(plugin.record_id(rec))
    id_col = (domain.get("pack") or {}).get("records", {}).get("id_column", "")
    for key in (id_col, "record_id", "invoice_no", "id"):
        if key and key in rec:
            return str(rec[key])
    return ""


def plugin_record_entity(plugin: Any, rec: dict, domain: dict) -> str:
    """Return the owning entity ID for one assessed record."""
    if hasattr(plugin, "record_entity"):
        return str(plugin.record_entity(rec))
    ent_key = domain["graph"]["entity_key"]
    for key in (ent_key, "entity_id"):
        if key in rec:
            return str(rec[key])
    return ""


def plugin_record_citations(plugin: Any, rec: dict) -> list[dict]:
    """Return all grounding citations attached to an assessed record."""
    if hasattr(plugin, "record_citations"):
        return list(plugin.record_citations(rec))
    return list(rec.get("citations") or [])


def plugin_changed_view(plugin: Any, rec: dict, was: str | None) -> dict:
    """Compact diff dict for one record whose status changed after investigation."""
    if hasattr(plugin, "changed_view"):
        return dict(plugin.changed_view(rec, was))
    return {k: v for k, v in rec.items() if k != "citations"} | {"was": was}


def plugin_verify_extras(plugin: Any, result: dict) -> dict:
    """Top-level headline metrics a domain wants surfaced in verify_findings()."""
    if hasattr(plugin, "verify_extras"):
        return dict(plugin.verify_extras(result))
    return {}


def plugin_batch_extras(batch: dict) -> dict:
    """Extra domain-specific payload fields on action_batch() beyond standard action/items/total."""
    return {k: v for k, v in batch.items() if k not in ("action", "items", "total")}


def plugin_ui_result(plugin: Any, result: dict, changed: list[dict], batch: dict, findings_hash: str | None) -> dict:
    """Serialize verified results for the web UI /api/run endpoint."""
    card = plugin.evidence_card(result, changed, batch) if hasattr(plugin, "evidence_card") else None
    if hasattr(plugin, "ui_result"):
        return {"card": card, **plugin.ui_result(result), "findings_hash": findings_hash}
    records = plugin_records(plugin, result)
    return {"card": card, "records": records, "findings_hash": findings_hash}


def plugin_entity_exposure(plugin: Any, case: CaseData, entity: str, domain: dict) -> dict:
    """Financial exposure of one entity for audit-materiality routing (SA 320).

    Uses ``plugin.entity_exposure(case, entity)`` when provided, otherwise sums the first positive integer
    monetary column in the domain's primary records table so any finance domain gets materiality routing for free.
    """
    if hasattr(plugin, "entity_exposure"):
        return dict(plugin.entity_exposure(case, entity))
    rec_cfg = (domain.get("pack") or {}).get("records") or {}
    table_name = rec_cfg.get("table")
    ent_col = rec_cfg.get("entity_column")
    where = rec_cfg.get("where") or {}
    if not table_name or not ent_col:
        return {"amount": 0, "at_risk_amount": 0, "case_total": 0, "share": 0.0}
    tbl_spec = ((domain.get("input") or {}).get("tables") or {}).get(table_name) or {}
    amt_cols = tbl_spec.get("positive_ints") or []
    amt_col = amt_cols[0] if amt_cols else None
    if not amt_col:
        return {"amount": 0, "at_risk_amount": 0, "case_total": 0, "share": 0.0}
    rows = [r for r in case.table(table_name) if all(r.get(k) == v for k, v in where.items())]
    def _amt(r: dict) -> int:
        v = str(r.get(amt_col) or "")
        return int(v) if v.isdigit() else 0
    case_total = sum(_amt(r) for r in rows)
    ent_amount = sum(_amt(r) for r in rows if r.get(ent_col) == entity)
    share = round(ent_amount / case_total, 4) if case_total > 0 else 0.0
    return {"amount": ent_amount, "at_risk_amount": ent_amount, "case_total": case_total, "share": share}
