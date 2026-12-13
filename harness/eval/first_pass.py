"""The no-AI floor: run only the deterministic first pass and the rules, then score.

  python -m harness.eval.first_pass CASE_DIR CARD [--domain domains/msme_43bh/domain.yaml]
"""

import argparse
import importlib
import json
from pathlib import Path

import yaml

from harness.graph.store import EvidenceGraph
from harness.ingest.reader import load_case
from harness.ingest.validate import ingest_case


def first_pass(case_dir: Path, domain_path: Path) -> tuple[dict, dict, dict]:
    domain = yaml.safe_load(domain_path.read_text())
    plugin = importlib.import_module(domain["plugin"])
    case, problems, _ = ingest_case(case_dir, domain)       # the same reading and row holds as the live harness
    if case is None:
        case = load_case(case_dir, domain)
    rows = [p for p in problems if not p.fatal]
    anomalies = (plugin.anomalies(case, rows) if hasattr(plugin, "anomalies")
                 else {"holds": {}, "skip_entries": set(), "warnings": [str(p) for p in rows]})
    graph = EvidenceGraph(case, domain)
    key = domain["graph"]["entity_key"]
    drafts = {r[key]: plugin.draft(graph, r[key]) for r in case.table(domain["graph"]["entity_table"])}
    _, result = plugin.compute(case, {e: d["facts"] for e, d in drafts.items()}, anomalies)
    flags = {e: [f.split(":")[0] for f in d["flags"]] for e, d in drafts.items() if d["flags"]}
    return domain, result, flags


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("case")
    ap.add_argument("card")
    ap.add_argument("--domain", default="domains/msme_43bh/domain.yaml")
    args = ap.parse_args()
    domain, result, flags = first_pass(Path(args.case), Path(args.domain))
    scorer = importlib.import_module(domain["scorer"])
    s = scorer.score_result(result, args.card, args.case)
    print(f"first pass only (no model): {len(flags)} entities flagged")
    print(json.dumps({k: sorted(set(v)) for k, v in flags.items()}))
    print(s.summary())


if __name__ == "__main__":
    main()
