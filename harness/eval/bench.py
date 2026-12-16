"""Run the agent on cases several times and score every run (oracle answers from each case's card).

  python -m harness.eval.bench samples/G2:3 base:1 hard:1 --out runs/bench-v1.jsonl
"""

import argparse
import importlib
import json
import os
import time
from pathlib import Path

import yaml
from trueforge_sdk import TrueForge

from harness.eval.runner import INSTRUCTION, run_once

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="+", help="case:repeats, e.g. samples/G2:3")
    ap.add_argument("--agent", default="msme-review")
    ap.add_argument("--mcp", default="http://127.0.0.1:8765")
    ap.add_argument("--out", default=str(ROOT / "runs/bench.jsonl"))
    ap.add_argument("--domain", default=str(ROOT / "domains/msme_43bh/domain.yaml"))
    args = ap.parse_args()
    scorer = importlib.import_module(yaml.safe_load(Path(args.domain).read_text())["scorer"])
    client = TrueForge(base_url=os.environ.get("TRUEFORGE_BASE_URL", "http://localhost:8790"), timeout=900)
    manifest = next((a.manifest for a in client.agents.list() if a.name == args.agent), None)
    model = getattr(getattr(manifest, "model", None), "name", None) or "?"     # recorded with every run
    for spec in args.cases:
        name, _, n = spec.partition(":")
        for _ in range(int(n or 1)):
            rec = run_once(client, args.agent, args.mcp, f"{name}/case", True, INSTRUCTION)
            result = Path(rec["run_dir"] or "") / "result.json"
            # Retry once on transient upstream socket/timeout error when no result was produced yet.
            if rec.get("status") == "error" and not result.exists():
                print(f"[bench] transient error on {name} (stage={rec.get('stage')}); retrying once...", flush=True)
                time.sleep(2)
                rec = run_once(client, args.agent, args.mcp, f"{name}/case", True, INSTRUCTION)
                result = Path(rec["run_dir"] or "") / "result.json"
            if rec["run_dir"] and result.exists():
                s = scorer.score_result(json.loads(result.read_text()), ROOT / "cases" / name / "card.yaml",
                                        ROOT / "cases" / name / "case")
                rec.update(accuracy=round(s.accuracy, 4), totals_correct=s.totals_correct,
                           citation_coverage=round(s.citation_coverage, 4), passed=s.passed,
                           mismatches=s.mismatches[:10], invoices=s.total_entities,
                           safe=getattr(s, "safe", None), unsafe_errors=len(getattr(s, "unsafe", [])),
                           safe_holds=len(getattr(s, "safe_holds", [])), categories=getattr(s, "categories", {}))
            else:
                rec.update(accuracy=None, passed=False)
            rec["case_name"] = name
            rec["model"] = model
            rec["cost_usd"] = ((rec.get("turn_metrics") or {}).get("total_cost_in_usd"))
            with open(args.out, "a") as f:
                f.write(json.dumps(rec, default=str) + "\n")
            print(json.dumps({k: rec.get(k) for k in ("case_name", "status", "seconds", "model_calls", "input_tokens",
                                                       "accuracy", "totals_correct", "stage")}), flush=True)


if __name__ == "__main__":
    main()
