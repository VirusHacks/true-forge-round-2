"""Score the test set offline: replay the facts the agent recorded in live runs through the rules. No model calls.

  python -m harness.eval.score_offline                      # every saved run under runs/final-20261214/facts/
  python -m harness.eval.score_offline --dir runs/x/facts   # another set
  python -m harness.eval.score_offline --collect runs/final-20261214/judged.jsonl [more.jsonl]
                                                            # save facts.json from local run folders into --dir

Each saved file holds what the agent recorded in one live run: the facts it read in the documents, each with its
quote. This command loads the case files again, recomputes every invoice with the domain's rules from those facts,
checks every citation against the documents, and scores the result against the case's expected answers (card.yaml,
the same answers the independent oracle produces). It takes seconds, costs nothing, and shows that each live answer
follows from the evidence the agent cited. It also catches a rules change that would alter a recorded answer.
"""

import argparse
import importlib
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import yaml

from harness.ingest.validate import ingest_case

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DIR = ROOT / "runs/final-20261214/facts"


def _domain(path: Path) -> dict:
    return yaml.safe_load(path.read_text())


def collect(run_files: list[Path], out_dir: Path) -> int:
    """Copy facts.json from each run's local folder, keyed by case and run, without machine paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    for rf in run_files:
        for line in rf.read_text().splitlines():
            r = json.loads(line)
            run_dir = Path(r.get("run_dir") or "")
            facts = run_dir / "facts.json"
            if not (r.get("case_name") and facts.exists()):
                continue
            name = f"{r['case_name'].replace('/', '__')}__{run_dir.name}.json"
            (out_dir / name).write_text(json.dumps({
                "case": r["case_name"], "model": r.get("model"), "agent": r.get("agent"), "run": run_dir.name,
                "live_accuracy": r.get("accuracy"), "facts": json.loads(facts.read_text())}, indent=1) + "\n")
            n += 1
    return n


def replay(case: str, facts: dict, domain: dict, plugin, scorer) -> tuple[object, str]:  # noqa: ANN001
    """Recompute one case from recorded facts and score it. Returns (score, error)."""
    base = ROOT / "cases" / case
    case_data, problems, _ = ingest_case(base / "case", domain)
    if case_data is None or any(p.fatal for p in problems):
        return None, "the case cannot be read"
    rows = [p for p in problems if not p.fatal]
    anomalies = (plugin.anomalies(case_data, rows) if hasattr(plugin, "anomalies")
                 else {"holds": {}, "skip_entries": set(), "warnings": [str(p) for p in rows]})
    _, result = plugin.compute(case_data, facts, anomalies)
    return scorer.score_result(json.loads(json.dumps(result, default=str)), base / "card.yaml", base / "case"), ""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    ap.add_argument("--domain", type=Path, default=ROOT / "domains/msme_43bh/domain.yaml")
    ap.add_argument("--collect", type=Path, nargs="*", help="run .jsonl files whose local run folders to save")
    a = ap.parse_args()
    if a.collect:
        print(f"saved {collect(a.collect, a.dir)} runs into {a.dir}")
        return
    domain = _domain(a.domain)
    plugin, scorer = importlib.import_module(domain["plugin"]), importlib.import_module(domain["scorer"])
    files = sorted(a.dir.glob("*.json"))
    if not files:
        sys.exit(f"no saved runs in {a.dir}")
    t0 = time.time()
    per_case: dict[str, list] = defaultdict(list)
    failures = []
    for f in files:
        saved = json.loads(f.read_text())
        s, err = replay(saved["case"], saved["facts"], domain, plugin, scorer)
        ok = bool(s) and s.passed
        per_case[saved["case"]].append((ok, s))
        if not ok:
            failures.append(f"{f.name}: {err or s.summary()}")
    print(f"{'case':16} {'runs':>4} {'exact':>5} {'unsafe':>6} {'invoices':>8} {'cited':>6}")
    exact = unsafe = 0
    for case, rs in sorted(per_case.items()):
        e = sum(ok for ok, _ in rs)
        u = sum(len(s.unsafe) > 0 for _, s in rs if s)
        inv = max((s.total_entities for _, s in rs if s), default=0)
        cited = min((s.cited_entities / s.total_entities for _, s in rs if s and s.total_entities), default=0)
        print(f"{case:16} {len(rs):>4} {e:>5} {u:>6} {inv:>8} {cited:>6.0%}")
        exact, unsafe = exact + e, unsafe + u
    print(f"\n{exact} / {len(files)} exact, {unsafe} unsafe, {len(per_case)} cases, "
          f"{time.time() - t0:.1f} s, no model calls")
    for line in failures:
        print("FAIL", line)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
