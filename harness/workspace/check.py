"""The daily check of a client workspace: the deterministic first pass and rules on the living case, as of today.

No model is called, so it is free, fast and the same every time. It answers: what falls due soon, what is already
late and what interest it is building up, what can't be decided until a document arrives, and what would not be
deductible if the year ended unpaid. The year-end review (a TrueForge session) then settles the flagged evidence.
"""

from __future__ import annotations

import shutil
import tempfile
import time
from datetime import date
from pathlib import Path

import yaml

from harness.eval.first_pass import evaluate
from harness.workspace.store import Workspace, stamp, tax_year_of, today


def _previous_year_view(ws: Workspace, on: date) -> Path | None:
    """A throwaway case folder for last tax year, reviewed as of today: CSVs copied, documents linked (not copied).
    Only from April to October, while last year's unpaid invoices still matter, and only if there are any."""
    if not 4 <= on.month <= 10:
        return None
    start, _ = tax_year_of(on)
    prev_start, prev_end = date(start.year - 1, 4, 1), date(start.year, 3, 31)
    ledger = ws.table("ledger.csv")
    if not any(r.get("type") == "INVOICE" and prev_start.isoformat() <= r.get("date", "") <= prev_end.isoformat()
               for r in ledger):
        return None
    tmp = Path(tempfile.mkdtemp(prefix=f"closedesk-{ws.id}-"))
    case = tmp / "case"
    case.mkdir()
    cfg_name = ws.domain["input"]["config_file"]
    for f in ws.live.iterdir():
        if f.is_dir():
            (case / f.name).symlink_to(f.resolve(), target_is_directory=True)
        elif f.suffix == ".csv":
            shutil.copy2(f, case / f.name)
    cfg = yaml.safe_load((ws.live / cfg_name).read_text())
    cfg.update({"case_id": f"{ws.id}-FY{prev_start.year}", "mode": "year_end_review", "as_of": on.isoformat(),
                "tax_year": {"start": prev_start.isoformat(), "end": prev_end.isoformat()}})
    (case / cfg_name).write_text(yaml.safe_dump(cfg, sort_keys=False))
    return case


def run_check(ws: Workspace, on: date | None = None) -> dict:
    """Check the workspace as of ``on`` (default today), save status.json, and return it."""
    on = on or today()
    t0 = time.perf_counter()
    with ws.lock():
        ws.ensure_case()
        ws.write_case_config(on)
        fp = evaluate(ws.live, ws.domain_path)
        prior_dir = _previous_year_view(ws, on)
        try:
            prior = evaluate(prior_dir, ws.domain_path) if prior_dir else None
        finally:
            if prior_dir:
                shutil.rmtree(prior_dir.parent, ignore_errors=True)
    mod = ws.module
    if mod is None or not hasattr(mod, "watch"):
        raise ValueError("this domain has no daily watch")
    status = mod.watch(fp, on, ws.settings, prior)
    status["checked_at"] = stamp()
    status["seconds"] = round(time.perf_counter() - t0, 2)
    status["documents"] = len(fp.case.documents)
    ws.save_status(status)
    from harness.workspace import ops
    ops.sync_notifications(ws, status, on=on)
    return status
