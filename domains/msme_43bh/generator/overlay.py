"""Apply a judge's overlay (a small YAML of changes) to a base card."""

import copy


def _merge(target: dict, changes: dict) -> None:
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _merge(target[key], value)
        else:
            target[key] = value


def apply_overlay(card: dict, overlay: dict) -> dict:
    """Return a new card. Supported keys (all optional):

    vendors:          {V07: {certificate: {category: Medium}}}   deep-merged into that vendor
    invoices:         {V44/001: {objection: null}}               deep-merged into that invoice
    add_invoices / add_payments / add_credit_notes:              lists appended as-is
    remove_payments:  [PAY-V44/001]                              payment ids to drop
    """
    out = copy.deepcopy(card)
    vendors = {v["id"]: v for v in out["vendors"]}
    for vid, changes in (overlay.get("vendors") or {}).items():
        _merge(vendors[vid], changes)
    invoices = {i["invoice_no"]: i for i in out["invoices"]}
    for no, changes in (overlay.get("invoices") or {}).items():
        _merge(invoices[no], changes)
    out["invoices"] += overlay.get("add_invoices") or []
    out["payments"] = [p for p in out.get("payments", []) if p["id"] not in set(overlay.get("remove_payments") or [])]
    out["payments"] += overlay.get("add_payments") or []
    out["credit_notes"] = out.get("credit_notes", []) + (overlay.get("add_credit_notes") or [])
    out["case_id"] = overlay.get("case_id", out["case_id"] + "-JUDGE")
    return out
