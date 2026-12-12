"""Atomic JSON persistence and crash-recovery checkpoints for a harness run.

Every state transition (start_case, record_facts, compute_review, verify_findings, release) writes
``checkpoint.json`` atomically via a same-directory temporary file + ``os.replace``. If the MCP
server restarts mid-review, ``Run.restore(run_dir, cases_root)`` reloads the case and replays all
recorded subagent facts so no investigation work is lost.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path

CHECKPOINT_VERSION = 1


def write_json_atomic(path: Path, payload: dict) -> None:
    """Write JSON atomically so a mid-write crash can never leave a truncated file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(payload, indent=1, default=str), encoding="utf-8")
    os.replace(tmp, path)


def save_checkpoint(run_dir: Path, payload: dict) -> Path:
    """Persist the latest review state into ``run_dir/checkpoint.json``."""
    target = Path(run_dir) / "checkpoint.json"
    record = {
        "version": CHECKPOINT_VERSION,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        **payload,
    }
    write_json_atomic(target, record)
    return target


def load_checkpoint(run_dir: Path) -> dict | None:
    """Read ``run_dir/checkpoint.json`` if present, else None."""
    target = Path(run_dir) / "checkpoint.json"
    if not target.exists():
        return None
    data = json.loads(target.read_text(encoding="utf-8"))
    if data.get("version") != CHECKPOINT_VERSION:
        raise ValueError(f"Unsupported checkpoint version: {data.get('version')!r}")
    return data
