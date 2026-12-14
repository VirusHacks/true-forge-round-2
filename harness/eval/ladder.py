"""The benchmark ladder on one model: what each layer adds, scored the same way for every rung.

  1 No AI           deterministic first pass + rules (harness.eval.first_pass)
  2 Pure AI         one prompt with everything pasted in (harness.eval.single_prompt, raw answer in runs/l0/)
  3 TrueForge only  TrueForge subagents + a plain file reader (harness.eval.bare, raw answer in runs/l1/)
  4 Full harness    TrueForge + our MCP harness: graph, packs, rules, verification, approvals (run files)

  python -m harness.eval.ladder samples/G2 hard-2 hard [--model truefoundry/deepseek-v4-1-flash]
"""

import argparse
import importlib
import json
from pathlib import Path

import yaml

from harness.eval.first_pass import first_pass
from harness.eval.report import load
from harness.eval.single_prompt import parse_csv

ROOT = Path(__file__).resolve().parents[2]
RUNG_NAMES = ["1 No AI", "2 Pure AI (one prompt)", "3 TrueForge only", "4 Full harness"]


def _cell(s, cost: float | None = None, seconds: float | None = None) -> dict:  # noqa: ANN001 - a Score
    return {"correct": s.total_entities - len(s.unsafe) - len(s.safe_holds) if hasattr(s, "unsafe") else None,
            "of": s.total_entities, "accuracy": s.accuracy, "totals": s.totals_correct, "unsafe": len(s.unsafe),
            "held": len(s.safe_holds), "cited": s.citation_coverage, "cost": cost, "seconds": seconds}


def _latest(rows: list[dict], rung: str, case: str, model: str) -> dict | None:
    hits = [r for r in rows if r.get("rung") == rung and r.get("model") == model
            and r.get("case", "").removeprefix("cases/").removesuffix("/case") == case]
    return hits[-1] if hits else None


def ladder(cases: list[str], model: str, domain_path: Path, harness_files: list[str]) -> dict:
    domain = yaml.safe_load(domain_path.read_text())
    scorer = importlib.import_module(domain["scorer"])
    rung_rows = [json.loads(x) for x in (ROOT / "runs/ladder.jsonl").read_text().splitlines() if x.strip()] \
        if (ROOT / "runs/ladder.jsonl").exists() else []
    harness_rows = load([f for f in harness_files if Path(f).exists()])
    out: dict = {}
    for case in cases:
        case_dir, card = ROOT / "cases" / case / "case", ROOT / "cases" / case / "card.yaml"
        tag = Path(case).name
        _, result, _ = first_pass(case_dir, domain_path)
        cells = {RUNG_NAMES[0]: _cell(scorer.score_result(result, card, case_dir), 0.0)}
        for name, rung, raw in ((RUNG_NAMES[1], "L0", "l0"), (RUNG_NAMES[2], "L1-trueforge-only", "l1")):
            rec = _latest(rung_rows, rung, case, model)
            text = ROOT / "runs" / raw / f"{tag}-{model.replace('/', '_')}.txt"
            if rec is None or not text.exists():
                cells[name] = None
                continue
            s = scorer.score_result(parse_csv(text.read_text()), card, case_dir)
            cells[name] = _cell(s, (rec.get("metrics") or {}).get("total_cost_in_usd"), rec.get("seconds"))
            cells[name]["status"] = rec.get("status")
        runs = [r for r in harness_rows if r["case_name"] == case and r.get("accuracy") is not None
                and (r.get("agent") in (model, "msme-review"))]
        if runs:
            r = runs[-1]
            cells[RUNG_NAMES[3]] = {"correct": round(r["accuracy"] * r["invoices"]), "of": r["invoices"],
                                    "accuracy": r["accuracy"], "totals": r["totals_correct"],
                                    "unsafe": r["unsafe_errors"], "held": r["safe_holds"], "cited": 1.0,
                                    "cost": r.get("cost_usd"), "seconds": r.get("seconds"),
                                    "runs": len(runs), "exact_runs": sum(bool(x.get("passed")) for x in runs)}
        else:
            cells[RUNG_NAMES[3]] = None
        out[case] = cells
    return out


def markdown(table: dict, model: str) -> str:
    lines = [f"Model for rungs 2–4: `{model}`. Correct = right status and amount; unsafe = a definite answer that is "
             "wrong (silent error); held = sent to a person, not answered; "
             "cited = share of answers that point to a file, page or row.", "",
             "| Case | Rung | Correct | Totals | Unsafe | Held | Cited | Time | Cost |",
             "|---|---|---|---|---|---|---|---|---|"]
    for case, cells in table.items():
        for name, c in cells.items():
            if c is None:
                lines.append(f"| {case} | {name} | not run | | | | | | |")
                continue
            runs = f" ({c['exact_runs']} of {c['runs']} runs exact)" if c.get("runs") else ""
            status = f" [{c['status']}]" if c.get("status") not in (None, "done") else ""
            lines.append(
                f"| {case} | {name} | {round(c['accuracy'] * c['of'])} of {c['of']}{runs}{status} | "
                f"{'exact' if c['totals'] else 'wrong'} | {c['unsafe']} | {c['held']} | {c['cited']:.0%} | "
                f"{'' if c['seconds'] is None else f'{c["seconds"]:.0f} s'} | "
                f"{'' if c['cost'] is None else f'${c["cost"]:.3f}'} |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="+")
    ap.add_argument("--model", default="truefoundry/deepseek-v4-1-flash")
    ap.add_argument("--domain", default=str(ROOT / "domains/msme_43bh/domain.yaml"))
    ap.add_argument("--harness", nargs="*", default=[str(ROOT / "runs/release-v6.jsonl"),
                                                     str(ROOT / "runs/hard2-v8.jsonl")])
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    table = ladder(args.cases, args.model, Path(args.domain), args.harness)
    print(json.dumps(table, indent=1, default=str) if args.json else markdown(table, args.model))


if __name__ == "__main__":
    main()
