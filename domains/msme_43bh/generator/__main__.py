"""CLI.

  python -m domains.msme_43bh.generator samples                       # cases/samples/G*/case + answers
  python -m domains.msme_43bh.generator base                          # cases/base/{card.yaml,case/,ANSWERS.*}
  python -m domains.msme_43bh.generator judge                         # cases/judge/J*: judge-style edits
  python -m domains.msme_43bh.generator render  CARD OUT              # any card → case folder
  python -m domains.msme_43bh.generator overlay OVERLAY OUT [--base cases/base/card.yaml]
"""

import argparse
import csv
import json
import shutil
from pathlib import Path

import yaml

from ..oracle import expected_answers
from .base import PLANTED, build_base_card
from .hard_case import HARD_PLANTED, build_hard_card
from .judge_set import build_judge_set
from .overlay import apply_overlay
from .render import render_case

ROOT = Path(__file__).resolve().parents[3]


def write_answers(card_path: Path, out_dir: Path) -> dict:
    ans = expected_answers(card_path)
    with (out_dir / "ANSWERS.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["invoice_no", "status", "reason", "acceptance_date", "due_date",
                    "disallowed_amount", "msmed_late"])
        for no, r in sorted(ans["invoices"].items()):
            w.writerow([no, r["status"], r["reason"] or "", r.get("acceptance_date") or "",
                        r.get("due_date") or "", r["disallowed"], r.get("msmed_late", "")])
    summary = {"disallowed_total": ans["disallowed_total"], "tax_effect": ans["tax_effect"]}
    (out_dir / "ANSWERS_SUMMARY.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def build(card: dict, out_dir: Path, seed: int, write_card: bool = True) -> dict:
    """Render ``card`` into ``out_dir/case`` and write the answers. Hand-written cards pass write_card=False."""
    out_dir.mkdir(parents=True, exist_ok=True)
    card_path = out_dir / "card.yaml"
    if write_card:
        card_path.write_text(yaml.safe_dump(card, sort_keys=False, allow_unicode=True))
    if (out_dir / "case").exists():
        shutil.rmtree(out_dir / "case")
    render_case(card, out_dir / "case", seed=seed)
    return write_answers(card_path, out_dir)


def main() -> None:
    ap = argparse.ArgumentParser(prog="generator")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("samples")
    sub.add_parser("base")
    sub.add_parser("hard")
    sub.add_parser("judge")
    rh = sub.add_parser("rehearse")
    rh.add_argument("--seed", type=int, required=True)
    r = sub.add_parser("render")
    r.add_argument("card")
    r.add_argument("out")
    o = sub.add_parser("overlay")
    o.add_argument("overlay")
    o.add_argument("out")
    o.add_argument("--base", default=str(ROOT / "cases/base/card.yaml"))
    args = ap.parse_args()

    if args.cmd == "samples":
        for case_dir in sorted((ROOT / "cases/samples").glob("G*")):
            card = yaml.safe_load((case_dir / "card.yaml").read_text())
            print(case_dir.name, build(card, case_dir, seed=1, write_card=False))
    elif args.cmd == "base":
        out = ROOT / "cases/base"
        print("BASE", build(build_base_card(), out, seed=7))
        notes = "\n".join(f"| {k} | {v} |" for k, v in sorted(PLANTED.items()))
        (out / "PLANTED.md").write_text("# Planted hard cases in the base case\n\n| Vendor | Case |\n|---|---|\n"
                                        + notes + "\n")
    elif args.cmd == "hard":
        out = ROOT / "cases/hard"
        card = build_hard_card()
        print("HARD", build(card, out, seed=11))
        lines = [f"| {k} | {HARD_PLANTED[k]} | {', '.join(v)} |" for k, v in card["planted"].items()]
        header = "# Planted situations in the hard case\n\n| Kind | What | Where |\n|---|---|---|\n"
        (out / "PLANTED.md").write_text(header + "\n".join(lines) + "\n")
    elif args.cmd == "judge":
        for jid, summary in build_judge_set(ROOT / "cases/samples", ROOT / "cases/judge",
                                            lambda c, d, seed: render_case(c, d, seed=seed)).items():
            print(jid, summary)
    elif args.cmd == "rehearse":
        from .rehearse import build_pair
        out = ROOT / "cases/rehearse" / f"s{args.seed}"
        cases = build_pair(ROOT / "cases/samples", args.seed)
        render = lambda c, d, seed: render_case(c, d, seed=seed)  # noqa: E731
        for jid, summary in build_judge_set(ROOT / "cases/samples", out, render, cases=cases,
                                            title=f"Rehearsal inputs (seed {args.seed})",
                                            how=f"`make rehearse SEED={args.seed}`").items():
            print(jid, summary)
        print((out / "README.md").read_text())
    elif args.cmd == "render":
        card = yaml.safe_load(Path(args.card).read_text())
        render_case(card, Path(args.out))
    elif args.cmd == "overlay":
        base = yaml.safe_load(Path(args.base).read_text())
        card = apply_overlay(base, yaml.safe_load(Path(args.overlay).read_text()))
        print(card["case_id"], build(card, Path(args.out), seed=7))


if __name__ == "__main__":
    main()
