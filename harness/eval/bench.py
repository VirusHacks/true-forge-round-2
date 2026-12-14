"""Run the agent on cases several times and score every run (oracle answers from each case's card).

  python -m harness.eval.bench samples/G2:3 base:1 hard:1 --out runs/bench-v1.jsonl
"""

import argparse
import importlib
import json
import os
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
    for spec in args.cases:
        name, _, n = spec.partition(":")
        for _ in range(int(n or 1)):
            rec = run_once(client, args.agent, args.mcp, f"{name}/case", True, INSTRUCTION)
            result = Path(rec["run_dir"] or "") / "result.json"
            if rec["run_dir"] and result.exists():
                s = scorer.score_result(json.loads(result.read_text()), ROOT / "cases" / name / "card.yaml",
                                        ROOT / "cases" / name / "case")
                rec.update(accuracy=round(s.accuracy, 4), totals_correct=s.totals_correct,
                           citation_coverage=round(s.citation_coverage, 4), passed=s.passed,
                           mismatches=s.mismatches[:10])
            else:
                rec.update(accuracy=None, passed=False)
            rec["case_name"] = name
            with open(args.out, "a") as f:
                f.write(json.dumps(rec, default=str) + "\n")
            print(json.dumps({k: rec.get(k) for k in ("case_name", "status", "seconds", "model_calls", "input_tokens",
                                                       "accuracy", "totals_correct", "stage")}), flush=True)


if __name__ == "__main__":
    main()
