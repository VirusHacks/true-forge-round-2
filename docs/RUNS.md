# Run log: every live batch, its model and its cost

> One line per batch of live model runs, newest first. Results are re-scored from the saved answers
> (`python -m harness.eval.report <file>`); cost is TrueForge's own turn metrics. Raw files are in `runs/`
> (kept locally, not in git). Total spend is `python -m harness.eval.spend`.

**Spend: $20.90 of $50** (13 Dec 2026). Of that, Opus 5.5 was $11.52 and Sonnet 5.5 $6.60, both for the one-off
model comparison; everything else together is under $2.50. Opus is no longer used.

## The ladder (one model, same scoring for every rung)

`python -m harness.eval.ladder samples/G2 hard-2 hard` builds this table; see EVALUATION.md (v9).

Model for rungs 2–4: `truefoundry/deepseek-v4-1-flash`. Correct = right status and amount; unsafe = a definite answer that is wrong (silent error); held = sent to a person, not answered; cited = share of answers that point to a file, page or row.

| Case | Rung | Correct | Totals | Unsafe | Held | Cited | Time | Cost |
|---|---|---|---|---|---|---|---|---|
| samples/G2 | 1 No AI | 3 of 4 | wrong | 1 | 0 | 100% |  | $0.000 |
| samples/G2 | 2 Pure AI (one prompt) | 4 of 4 | exact | 0 | 0 | 0% | 10 s | $0.003 |
| samples/G2 | 3 TrueForge only | 4 of 4 | exact | 0 | 0 | 0% | 20 s | $0.007 |
| samples/G2 | 4 Full harness | 4 of 4 (3 of 3 runs exact) | exact | 0 | 0 | 100% | 38 s | $0.006 |
| hard-2 | 1 No AI | 7 of 12 | wrong | 3 | 2 | 100% |  | $0.000 |
| hard-2 | 2 Pure AI (one prompt) | 12 of 12 | exact | 0 | 0 | 0% | 10 s | $0.004 |
| hard-2 | 3 TrueForge only | 11 of 12 | wrong | 1 | 0 | 0% | 30 s | $0.010 |
| hard-2 | 4 Full harness | 12 of 12 (1 of 1 runs exact) | exact | 0 | 0 | 100% | 26 s | $0.028 |
| hard | 1 No AI | 100 of 600 | wrong | 2 | 498 | 100% |  | $0.000 |
| hard | 2 Pure AI (one prompt) | 0 of 600 | wrong | 0 | 0 | 0% | 75 s | $0.033 |
| hard | 3 TrueForge only | 0 of 600 [error] | wrong | 0 | 0 | 0% | 321 s | $0.327 |
| hard | 4 Full harness | 600 of 600 (3 of 3 runs exact) | exact | 0 | 0 | 100% | 105 s | $0.075 |

## Batches

| Date | Batch (raw file) | What | Model | Runs | Exact | Unsafe | Cost |
|---|---|---|---|---|---|---|---|
| 13 Dec | `ladder.jsonl` | Ladder rungs 2–3 on G2, hard-2, hard (pure AI ×3 on hard: 32K output, 64K output with a 128K context, 64K output with the full context) | DeepSeek V4.1 Flash | 8 | see ladder | see ladder | $0.470 |
| 13 Dec | `smoke-20261213-1201.jsonl` | Smoke after the triage and release fixes: G2, J05, J10 | DeepSeek V4.1 Flash | 3 | 3 | 0 | $0.020 |
| 13 Dec | `hard2-v8.jsonl` | Held-out hard-2 | DeepSeek V4.1 Flash | 1 | 1 | 0 | $0.028 |
| 13 Dec | `final-v7.jsonl` | Final confirmation (stopped after 2 to save credit) | DeepSeek V4.1 Flash | 2 | 2 | 0 | $0.011 |
| 13 Dec | `rehearse-v7.jsonl` | 12 random judge-style inputs (`make rehearse`) | DeepSeek V4.1 Flash | 12 | 12 | 0 | $0.089 |
| 12 Dec | `release-v6.jsonl` | Release tier: every case ×3 (samples, J01–J12, base, hard) | DeepSeek V4.1 Flash | 51 | 51 | 0 | $0.547 |
| 12 Dec | `models-v6.jsonl` | Model comparison: the 17 cases once each | Haiku 5.5, Sonnet 5.5, Opus 5.5 | 51 | 51 | 0 | $18.51 |
| 12 Dec | `smoke-v6.jsonl` | Smoke: G2, J05, J07 | DeepSeek V4.1 Flash | 3 | 3 | 0 | $0.022 |
| 12 Dec | `bench-v5.jsonl`, `bench-v5b.jsonl` | v5 regression; v5b found the PO-as-amendment shortcut on base (fixed by a guard) | DeepSeek V4.1 Flash | 22 | 21 | 15 | $0.362 |
| 12 Dec | `bench-v3*.jsonl`, `bench-v2*.jsonl`, `bench-v1.jsonl`, `phase3-*.jsonl`, `hard.jsonl`, `gate-g2.jsonl` | Earlier builds (v0–v3); scored against today's keys some fail because the data and rules were fixed since | Gemini 3.5 Flash-Lite (free), then DeepSeek | 49 | — | — | ≈ $0.40 |
| 12 Dec | `l0.jsonl` | First pure-AI baselines on G2 and hard | Flash-Lite, Gemini 3.1 Pro, Haiku, Sonnet, gpt-oss-120b | 12 | — | — | $0.42 |

Since v6 (the build that is demoed): **120 of 120 harness runs exact, 0 unsafe**, on four models (release 51, models 51, rehearsal 12, final 2, hard-2 1, smoke 3).

## To do before the freeze

- Model comparison on the same 17 cases is done (v6). A cheaper-models row (GLM 5.3 Flash, gpt-oss-120b) would
  complete the cost story; about $0.50.
- The ladder is complete on DeepSeek. A repeat (n = 3) of rungs 2–3 on hard-2 would show how often a plain
  model slips on arithmetic; about $0.05.
