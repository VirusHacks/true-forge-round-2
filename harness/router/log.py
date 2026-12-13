"""Which router decisions belong to one review. Each decision records the harness's run folder once the review has
one; calls made before start_case (no folder yet) are matched by case within a minute before the folder appeared.
Older logs without the folder fall back to the case and a tight time window."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path


def decisions_for(log: Path, run_dir: Path, case: str | None, updated_at: str | None) -> list[dict]:
    m = re.search(r"(\d{8})-(\d{6})(?:-\d+)?$", run_dir.name)
    if not (log.exists() and m and case):
        return []
    start = datetime.strptime(m[1] + m[2], "%Y%m%d%H%M%S")
    try:
        end = datetime.fromisoformat(str(updated_at)) if updated_at else datetime.max
    except ValueError:
        end = datetime.max
    out = []
    for line in log.read_text().splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("run") == run_dir.name:
            out.append(rec)
            continue
        if rec.get("case") != case or rec.get("run") not in (None, ""):
            continue
        try:
            at = datetime.fromisoformat(rec.get("at", ""))
        except ValueError:
            continue
        before_folder = "run" in rec and start - timedelta(seconds=60) <= at <= start + timedelta(seconds=2)
        old_log = "run" not in rec and start - timedelta(seconds=10) <= at <= end + timedelta(seconds=10)
        if before_folder or old_log:
            out.append(rec)
    return out[:1000]
