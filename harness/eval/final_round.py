"""The final test round before the freeze, in batches, with a hard spending limit checked before every batch.

  python -m harness.eval.final_round [--cap 35] [--only judged,ladder,models,routing,rehearse]

Batches (every model call through TrueForge):
  judged    the judged agent (DeepSeek V4.1 Flash, full harness) x3 on the full test set
  ladder    rungs 2 and 3 of the ladder (one prompt; TrueForge without our harness) on G2, hard-2, hard
  models    six other models through the harness, x1 on the full test set (no Opus, no Sonnet: cost)
  routing   our router on the full test set; the TrueFoundry gateway router on G2, J05, hard-2
  rehearse  five random judge-style inputs (a normal and a hard one each), built from the rubric

Before each batch: the spend so far (TrueForge's own turn metrics) plus the batch's estimate must stay under --cap.
Everything lands in runs/final-<stamp>/ and is summarised by harness.eval.report.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from harness.eval.spend import spend

ROOT = Path(__file__).resolve().parents[2]
SMALL = ["samples/G1", "samples/G2", "samples/G3"] + [f"judge/J{i:02d}" for i in range(1, 13)]
FULL = [*SMALL, "base", "hard", "hard-2"]
MODELS = ["glm-5-3-flash", "mimo-v2-6-flash", "claude-haiku-5-5", "minimax-m3-1-flash", "qwen3-8-27b", "gpt-oss-120b"]
ESTIMATE = {"judged": 0.65, "ladder": 0.50, "models": 2.60, "routing": 1.10, "rehearse": 0.10}


def run(cmd: list[str], log: Path) -> int:
    print("$", " ".join(cmd), flush=True)
    with log.open("a") as f:
        f.write(f"\n$ {' '.join(cmd)}\n")
        f.flush()
        return subprocess.run(cmd, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT).returncode


def bench(cases: list[str], repeats: int, out: Path, log: Path, agent: str = "msme-review") -> int:
    return run([sys.executable, "-m", "harness.eval.bench", *[f"{c}:{repeats}" for c in cases], "--agent", agent,
                "--out", str(out)], log)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=float, default=35.0, help="stop before the recorded total spend passes this")
    ap.add_argument("--only", default=",".join(ESTIMATE))
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    out = Path(args.out) if args.out else ROOT / "runs" / f"final-{time.strftime('%Y%m%d-%H%M')}"
    out.mkdir(parents=True, exist_ok=True)
    log = out / "log.txt"
    ledger = out / "spend.jsonl"

    def guard(batch: str) -> bool:
        total = spend()["total_usd"]
        ok = total + ESTIMATE[batch] <= args.cap
        rec = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "batch": batch, "spent_before": total,
               "estimate": ESTIMATE[batch], "cap": args.cap, "run": ok}
        ledger.open("a").write(json.dumps(rec) + "\n")
        print(f"[{batch}] spent so far ${total:.2f}, estimate ${ESTIMATE[batch]:.2f}, cap ${args.cap:.2f}: "
              f"{'run' if ok else 'SKIPPED (would pass the cap)'}", flush=True)
        return ok

    for batch in args.only.split(","):
        if not guard(batch):
            continue
        t0 = time.time()
        if batch == "judged":
            bench(FULL, 3, out / "judged.jsonl", log)
        elif batch == "ladder":
            for case in ("samples/G2", "hard-2", "hard"):
                d, card = f"cases/{case}/case", f"cases/{case}/card.yaml"
                run([sys.executable, "-m", "harness.eval.single_prompt", d, card, "--model",
                     "truefoundry/deepseek-v4-1-flash", "--out", str(ROOT / "runs/ladder.jsonl"),
                     "--max-tokens", "32000"], log)
                run([sys.executable, "-m", "harness.eval.bare", d, card, "--model", "truefoundry/deepseek-v4-1-flash",
                     "--out", str(ROOT / "runs/ladder.jsonl")], log)
        elif batch == "models":
            for m in MODELS:
                if m != MODELS[0] and not guard("models"):
                    break
                bench(FULL, 1, out / "models.jsonl", log, agent=f"msme-review-{m}")
        elif batch == "routing":
            bench(FULL, 1, out / "routing-ours.jsonl", log, agent="msme-review-graph-routed")
            bench(["samples/G2", "judge/J05", "hard-2"], 1, out / "routing-gateway.jsonl", log,
                  agent="msme-review-routed")
        elif batch == "rehearse":
            for seed in (61, 62, 63, 64, 65):
                run([sys.executable, "-m", "domains.msme_43bh.generator", "rehearse", "--seed", str(seed)], log)
                bench([f"rehearse/s{seed}/S{seed}N", f"rehearse/s{seed}/S{seed}H"], 1, out / "rehearse.jsonl", log)
        print(f"[{batch}] done in {time.time() - t0:.0f} s", flush=True)
    print(f"final spend: ${spend()['total_usd']:.2f}; results in {out}", flush=True)


if __name__ == "__main__":
    main()
