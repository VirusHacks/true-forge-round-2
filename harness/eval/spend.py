"""How many TrueFoundry credits have we used? Read from TrueForge's own turn metrics.

  python -m harness.eval.spend            # total, by model, and the next alert threshold

Free-tier calls (no gateway cost) report no cost and count as $0.
"""

import json
import os
import urllib.request
from collections import defaultdict

BASE = os.environ.get("TRUEFORGE_BASE_URL", "http://localhost:8790")
THRESHOLDS = [5, 10, 15, 20, 30, 40, 50]


def _get(path: str) -> dict:
    with urllib.request.urlopen(BASE + path, timeout=30) as r:
        return json.loads(r.read())


def spend() -> dict:
    by_model: dict[str, float] = defaultdict(float)
    sessions, token = 0, None
    while True:
        page = _get("/api/v1/sessions?limit=25" + (f"&page_token={token}" if token else ""))
        for s in page["data"]:
            sessions += 1
            agent = s.get("agent") or {}
            model = ((agent.get("spec") or {}).get("model") or {}).get("name") or agent.get("name") or "?"
            for t in _get(f"/api/v1/sessions/{s['id']}/turns").get("data", []):
                cost = ((t.get("state") or {}).get("metrics") or {}).get("total_cost_in_usd") or 0
                by_model[model] += cost
        token = (page.get("pagination") or {}).get("next_page_token")
        if not token:
            break
    total = sum(by_model.values())
    crossed = [t for t in THRESHOLDS if total >= t]
    upcoming = next((t for t in THRESHOLDS if total < t), None)
    return {"total_usd": round(total, 4), "by_model": {k: round(v, 4) for k, v in by_model.items() if v},
            "sessions": sessions, "crossed": crossed, "next_alert_at": upcoming}


if __name__ == "__main__":
    print(json.dumps(spend(), indent=1))
