"""Turn benchmark run files into the tables EVALUATION.md quotes, so every number has n and a raw file behind it.

  python -m harness.eval.report runs/bench-v5.jsonl [more.jsonl ...] [--md]

Per suite and model: runs, pass^k (every run of a case exact), accuracy, unsafe errors (a definite answer that is
wrong: the one outcome we promise never happens), safe holds, approval used, median time / tokens / cost, and cost
per 1,000 invoices. Then each case, and the per-category scores where a case plants categories.
"""

import argparse
import importlib
import json
import statistics
from collections import defaultdict
from pathlib import Path


def _suite(case: str) -> str:
    return case.split("/")[0] if "/" in case else case


def _median(xs: list[float]) -> float:
    return statistics.median(xs) if xs else 0.0


ROOT = Path(__file__).resolve().parents[2]


def _rescore(r: dict, scorer) -> None:  # noqa: ANN001 - the domain's scorer module
    """Score again from the saved result.json, so old and new run files are measured the same way."""
    result = Path(r.get("run_dir") or "") / "result.json"
    card = ROOT / "cases" / r["case_name"] / "card.yaml"
    if not (r.get("run_dir") and result.exists() and card.exists() and result.stat().st_mtime >= card.stat().st_mtime):
        r["_stored_score"] = True       # missing folder or older than current card.yaml: use recorded score
        return
    s = scorer.score_result(json.loads(result.read_text()), card, ROOT / "cases" / r["case_name"] / "case")
    r.update(accuracy=s.accuracy, totals_correct=s.totals_correct, passed=s.passed, invoices=s.total_entities,
             mismatches=s.mismatches[:5], unsafe_errors=len(getattr(s, "unsafe", [])),
             safe_holds=len(getattr(s, "safe_holds", [])), categories=getattr(s, "categories", {}))


def load(paths: list[str], domain: str = "domains/msme_43bh/domain.yaml") -> list[dict]:
    import yaml
    scorer = importlib.import_module(yaml.safe_load((ROOT / domain).read_text())["scorer"])
    rows = []
    for p in paths:
        for line in Path(p).read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                r["case_name"] = (r.get("case_name") or r.get("case", "")).removesuffix("/case")
                if r.get("cost_usd") is None:
                    r["cost_usd"] = (r.get("turn_metrics") or {}).get("total_cost_in_usd")
                _rescore(r, scorer)
                r["_file"] = p
                rows.append(r)
    stored = sum(1 for r in rows if r.get("_stored_score"))
    if stored:
        print(f"note: {stored} of {len(rows)} runs use the score recorded when they ran (their run folders are not on "
              "this machine); `make score` replays the saved facts of the final release offline")
    return rows


def summarise(rows: list[dict]) -> dict:
    by_case: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_case[r["case_name"]].append(r)
    ok = [r for r in rows if r.get("passed")]
    invoices = sum(r.get("invoices") or 0 for r in rows)
    cost = [r["cost_usd"] for r in rows if r.get("cost_usd") is not None]
    return {
        "runs": len(rows), "cases": len(by_case),
        "pass_k": sum(all(x.get("passed") for x in v) for v in by_case.values()),
        "passed_runs": len(ok),
        "accuracy": sum(r.get("accuracy") or 0 for r in rows) / len(rows) if rows else 0,
        "unsafe": sum(r.get("unsafe_errors") or 0 for r in rows),
        "safe_holds": sum(r.get("safe_holds") or 0 for r in rows),
        "approved": sum(r.get("stage") == "released" for r in rows),
        "seconds": _median([r.get("seconds") or 0 for r in rows]),
        "max_seconds": max((r.get("seconds") or 0 for r in rows), default=0),
        "tokens": _median([r.get("input_tokens") or 0 for r in rows]),
        "cost": _median(cost) if cost else None,
        "cost_total": sum(cost) if cost else None,
        "per_1k_invoices": (sum(cost) / invoices * 1000) if cost and invoices else None,
    }


def _money(x: float | None) -> str:
    return "—" if x is None else f"${x:.4f}" if x < 0.1 else f"${x:.2f}"


def report(rows: list[dict]) -> str:
    out = ["| Suite | Model | Runs | Cases exact every run (pass^k) | Mean accuracy | Unsafe errors | Safe holds "
           "| Approval used | Median time (max) | Median input tokens | Median cost | Cost per 1,000 invoices |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        groups[(_suite(r["case_name"]), r.get("model") or "?")].append(r)
    for (suite, model), rs in sorted(groups.items()):
        s = summarise(rs)
        out.append(f"| {suite} | {model} | {s['runs']} | {s['pass_k']} of {s['cases']} | {s['accuracy']:.1%} "
                   f"| {s['unsafe']} | {s['safe_holds']} | {s['approved']} of {s['runs']} "
                   f"| {s['seconds']:.0f} s ({s['max_seconds']:.0f} s) | {s['tokens'] / 1000:.0f}K "
                   f"| {_money(s['cost'])} | {_money(s['per_1k_invoices'])} |")
    out += ["", "| Case | Runs | Exact | Accuracy (worst run) | Unsafe | Median time | Median tokens | Notes |",
            "|---|---|---|---|---|---|---|---|"]
    by_case: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_case[r["case_name"]].append(r)
    for case, rs in sorted(by_case.items()):
        worst = min(rs, key=lambda r: r.get("accuracy") or 0)
        notes = "; ".join(worst.get("mismatches") or [])[:120]
        out.append(f"| {case} | {len(rs)} | {sum(bool(r.get('passed')) for r in rs)} of {len(rs)} "
                   f"| {(worst.get('accuracy') or 0):.1%} | {sum(r.get('unsafe_errors') or 0 for r in rs)} "
                   f"| {_median([r.get('seconds') or 0 for r in rs]):.0f} s "
                   f"| {_median([r.get('input_tokens') or 0 for r in rs]) / 1000:.0f}K | {notes} |")
    cats: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for r in rows:
        for c, (ok, n) in (r.get("categories") or {}).items():
            cats[c][0] += ok
            cats[c][1] += n
    if cats:
        out += ["", "| Planted category (all runs) | Correct |", "|---|---|"]
        out += [f"| {c} | {ok} of {n} ({ok / n:.0%}) |" for c, (ok, n) in sorted(cats.items()) if n]
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    args = ap.parse_args()
    rows = load(args.files)
    print(report(rows))
    exact = sum(bool(r.get("passed")) for r in rows)
    unsafe = sum(r.get("unsafe_errors") or 0 for r in rows)
    print(f"\nScore: {exact}/{len(rows)} runs exact (every invoice and both totals), {unsafe} unsafe errors")


if __name__ == "__main__":
    main()
