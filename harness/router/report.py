"""Compare our router with a fixed model, case by case, from the run files and the router's decision log.

  python -m harness.router.report runs/graph-router-full.jsonl --baseline runs/release-v6.jsonl [--md]

For the router: exact (re-scored from the saved result), time, the cost the gateway charged (from the decision log),
the models used and every step up the ladder with its reason. For the baseline: exact, time and TrueForge's cost.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from harness.eval.report import load
from harness.router.log import decisions_for

ROOT = Path(__file__).resolve().parents[2]
LOG = ROOT / "runs/router/decisions.jsonl"


def router_rows(files: list[str]) -> list[dict]:
    rows = []
    for r in load(files):
        d = Path(r.get("run_dir") or "")
        cp = json.loads((d / "checkpoint.json").read_text()) if (d / "checkpoint.json").exists() else {}
        dec = decisions_for(LOG, d, cp.get("case"), cp.get("updated_at"))
        moved = [x for x in dec if x.get("refusals") or x.get("attempts")
                 or any("up" in y for y in x.get("reasons", []))]
        rows.append({"case": r["case_name"], "exact": bool(r.get("passed")), "unsafe": r.get("unsafe_errors") or 0,
                     "seconds": r.get("seconds"), "calls": len(dec), "cost": sum(x.get("cost_usd") or 0 for x in dec),
                     "models": dict(Counter(x["model"] for x in dec)), "moved": moved,
                     "tf_cost": r.get("cost_usd") or 0})
    return rows


def baseline_rows(files: list[str]) -> dict:
    by_case: dict = defaultdict(list)
    for r in load(files):
        by_case[r["case_name"]].append(r)
    return {c: {"exact": sum(bool(x.get("passed")) for x in v), "runs": len(v),
                "seconds": statistics.median([x.get("seconds") or 0 for x in v]),
                "cost": statistics.median([x.get("cost_usd") or 0 for x in v])} for c, v in by_case.items()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--baseline", nargs="*", default=[str(ROOT / "runs/release-v6.jsonl")])
    args = ap.parse_args()
    rows, base = router_rows(args.files), baseline_rows(args.baseline)
    print("| Case | Router: exact | Time | Calls | Models | Cost (TrueForge) | Cost (gateway) "
          "| Fixed DeepSeek: exact | Time | Cost (TrueForge) |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for x in rows:
        b = base.get(x["case"], {})
        models = ", ".join(f"{m.split('-')[0]} {n}" for m, n in x["models"].items())
        print(f"| {x['case']} | {'yes' if x['exact'] else 'NO'} | {x['seconds']:.0f} s | {x['calls']} | {models} | "
              f"${x['tf_cost']:.4f} | ${x['cost']:.4f} | {b.get('exact', '-')}/{b.get('runs', '-')} | "
              f"{b.get('seconds', 0):.0f} s | "
              f"${b.get('cost', 0):.4f} |")
    n = len(rows)
    med = statistics.median([x["seconds"] for x in rows])
    print(f"\nRouter: {sum(x['exact'] for x in rows)}/{n} exact, {sum(x['unsafe'] for x in rows)} unsafe, "
          f"${sum(x['tf_cost'] for x in rows):.4f} (TrueForge) / ${sum(x['cost'] for x in rows):.4f} (gateway) "
          f"for {n} cases, median {med:.0f} s")
    same = [base[x["case"]] for x in rows if x["case"] in base]
    if same:
        print(f"Fixed DeepSeek on the same cases: ${sum(b['cost'] for b in same):.4f} (TrueForge, medians per case), "
              f"median {statistics.median([b['seconds'] for b in same]):.0f} s")
    moved = [(x["case"], m) for x in rows for m in x["moved"]]
    print(f"Steps up the ladder: {len(moved)}")
    for case, m in moved:
        why = "; ".join(m.get("attempts", []) + m["reasons"])
        print(f"  {case}: {m['thread']} {m.get('entity') or ''} -> {m['model']}: {why}")


if __name__ == "__main__":
    main()
