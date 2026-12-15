"""Calibrate the router from our own live runs: for each difficulty band, the cheapest ladder model that was reliable.

Each benchmark run file (runs/*.jsonl) records the model, the case and the run folder. Every run is scored again from
its saved result (harness.eval.report), each case is put in the band of its hardest flagged entity (the first pass
and the domain's routing weights, no model), and for each band we keep the cheapest ladder model with at least
`min_runs` runs there, all of them reliable (`target_exact`, 0 unsafe errors). No evidence for a band: the strongest
model. The orchestrator's tier is the cheapest model reliable on every run it made.

  python -m harness.router.calibrate [runs/release-v6.jsonl runs/models-v6.jsonl ...]
"""

from __future__ import annotations

import argparse
import glob
import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import yaml

from harness.eval.first_pass import first_pass
from harness.eval.report import load
from harness.router.difficulty import band, score

ROOT = Path(__file__).resolve().parents[2]


def case_band(case_name: str, domain_path: Path, cache: dict) -> int | None:
    if case_name not in cache:
        case_dir = ROOT / "cases" / case_name / "case"
        if not case_dir.is_dir():
            cache[case_name] = None
        else:
            domain, _, flags = first_pass(case_dir, domain_path)
            cfg = domain.get("routing") or {}
            cache[case_name] = max((band(score(f, cfg)[0], cfg) for f in flags.values()), default=0)
    return cache[case_name]


def run_time(r: dict) -> str:
    """When the run happened, from its folder name (<case>-YYYYMMDD-HHMMSS), as YYYY-MM-DDTHH:MM."""
    m = re.search(r"(\d{8})-(\d{4})\d{2}(?:-\d+)?$", str(r.get("run_dir") or ""))
    return f"{m[1][:4]}-{m[1][4:6]}-{m[1][6:]}T{m[2][:2]}:{m[2][2:]}" if m else ""


def evidence(files: list[str], ladder: list[dict], domain_path: Path, since: str = "") -> dict:
    """{model: {band: {"runs", "exact", "unsafe", "cost"}}} for the ladder's models, runs of the current build only."""
    names = {m["name"]: m["name"] for m in ladder}
    table: dict = defaultdict(lambda: defaultdict(lambda: {"runs": 0, "exact": 0, "unsafe": 0, "cost": 0.0}))
    cache: dict = {}
    for r in load(files):
        model = str(r.get("model") or "").split("/")[-1]
        if model not in names or r.get("accuracy") is None or (since and run_time(r) < since):
            continue
        b = case_band(r["case_name"], domain_path, cache)
        if b is None:
            continue
        cell = table[model][b]
        cell["runs"] += 1
        cell["exact"] += bool(r.get("passed"))
        cell["unsafe"] += int(r.get("unsafe_errors") or 0)
        cell["cost"] += float(r.get("cost_usd") or 0)
    return {m: {str(b): dict(v) for b, v in bands.items()} for m, bands in table.items()}


def choose(table: dict, ladder: list[dict], n_bands: int, target: float, min_runs: int) -> dict:
    def reliable(cells: list[dict]) -> bool:
        runs = sum(c["runs"] for c in cells)
        if runs < min_runs or sum(c["unsafe"] for c in cells):
            return False
        return sum(c["exact"] for c in cells) / runs >= target

    bands, why = {}, {}
    for b in range(n_bands):
        pick = next((i for i, m in enumerate(ladder) if reliable([table.get(m["name"], {}).get(str(b))
                                                                    or {"runs": 0, "exact": 0, "unsafe": 0}])), None)
        tier = pick if pick is not None else len(ladder) - 1
        floor = bands.get(str(b - 1), 0)          # a harder band never starts on a cheaper model than an easier one
        bands[str(b)] = max(tier, floor)
        why[str(b)] = ("cheapest reliable" if pick is not None else "no evidence: strongest") + \
            (" (raised to match the easier band)" if floor > tier else "")
    main = next((i for i, m in enumerate(ladder) if reliable(list(table.get(m["name"], {}).values()))), len(ladder) - 1)
    return {"bands": bands, "main": main, "why": why}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--config", default=str(ROOT / "config/router.yaml"))
    ap.add_argument("--domain", default=str(ROOT / "domains/msme_43bh/domain.yaml"))
    args = ap.parse_args()
    cfg = yaml.safe_load(Path(args.config).read_text())
    files = args.files or sorted(
        f for pat in ("runs/*.jsonl", "runs/final-*/*.jsonl")
        for f in glob.glob(str(ROOT / pat))
        if "router" not in Path(f).name and "routing-" not in Path(f).name and "spend" not in Path(f).name
    )
    domain_cfg = yaml.safe_load(Path(args.domain).read_text()).get("routing") or {}
    n_bands = len(domain_cfg.get("bands") or [0.34, 0.67]) + 1
    table = evidence(files, cfg["ladder"], Path(args.domain), str(cfg["calibration"].get("since", "")))
    rule = cfg["calibration"]
    cal = choose(table, cfg["ladder"], n_bands, float(rule["target_exact"]), int(rule["min_runs"]))
    out = {**cal, "ladder": [m["name"] for m in cfg["ladder"]], "evidence": table,
           "made": datetime.now().isoformat(timespec="seconds"), "from": [Path(f).name for f in files],
           "rule": f"cheapest ladder model with >= {rule['min_runs']} runs in the band, exact >= "
                   f"{rule['target_exact']:.0%}, 0 unsafe; runs since {rule.get('since', 'any time')}; "
                   "a harder band never starts cheaper"}
    path = ROOT / cfg.get("calibration_file", "config/router.calibration.json")
    path.write_text(json.dumps(out, indent=1) + "\n")
    print(f"wrote {path.relative_to(ROOT)}: bands {cal['bands']} main {cal['main']} ({out['ladder']})")
    for m in out["ladder"]:
        cells = table.get(m, {})
        print(f"  {m:22s}" + "  ".join(f"band {b}: {c['exact']}/{c['runs']} exact, {c['unsafe']} unsafe"
                                        for b, c in sorted(cells.items())))


if __name__ == "__main__":
    main()
