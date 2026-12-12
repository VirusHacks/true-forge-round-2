"""A mock action ledger: records what would be paid, filed or sent. Never touches real systems."""

import json
from datetime import datetime
from pathlib import Path


class ActionLedger:
    def __init__(self, run_dir: Path):
        self.path = Path(run_dir) / "actions.jsonl"

    def record(self, action: str, payload: dict) -> dict:
        entry = {"action": action, "at": datetime.now().isoformat(timespec="seconds"), **payload}
        with self.path.open("a") as f:
            f.write(json.dumps(entry, default=str) + "\n")
        return entry
