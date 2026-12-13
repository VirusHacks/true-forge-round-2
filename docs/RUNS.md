# Run log: every live batch, its model and its cost

> One line per batch of live model runs, newest first. Results are re-scored from the saved answers
> (`python -m harness.eval.report <file>`); cost is TrueForge's own turn metrics. Raw files are in `runs/`
> (kept locally, not in git). Total spend is `python -m harness.eval.spend`.

**Spend: $23.25 of $50** (13 Dec 2026). Of that, Opus 5.5 was $11.52 and Sonnet 5.5 $6.60, both for the one-off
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

## Models compared (harness, the same 17 cases: 3 samples, J01–J12, base, hard)

| Model | Runs | Exact | Unsafe | Asked for both approvals | Median small case | base | hard | Cost of the 17 |
|---|---|---|---|---|---|---|---|---|
| **DeepSeek V4.1 Flash** (default) | 51 (×3) | 51 | 0 | 51 | 21 s | 53 s | 108 s | $0.18 |
| GLM 5.3 Flash | 17 | 17 | 0 | 17 | 18 s | 49 s | 99 s | $0.13 |
| MiMo v2.6 Flash | 17 | 17 | 0 | 16 | 66 s | 124 s | 325 s | $0.12 |
| Claude Haiku 5.5 (fallback) | 17 | 17 | 0 | 17 | 15 s | 43 s | 93 s | $0.39 |
| MiniMax M3.1 Flash | 17 | 16 | 1 → 0 | 17 | 21 s | 45 s | 413 s | $0.27 |
| Qwen3 8 27B | 17 | 17 | 0 | 17 | 87 s | 579 s | 716 s | $0.75 |
| gpt-oss-120b | 17 | 16 | 1 | 8 | 45 s | 182 s | 1,270 s | $0.78 |
| Claude Sonnet 5.5 | 17 | 17 | 0 | 17 | 16 s | 38 s | 86 s | $6.60 |
| Claude Opus 5.5 | 17 | 17 | 0 | 17 | 16 s | 48 s | 127 s | $11.52 |
| Kimi K3 | 1 (G2 only) | 1 | 0 | 1 | 89 s | | | stopped: $0.26 for one small case |

- **Every model gets the answers right through the harness**; models differ in speed, cost and discipline.
- **Two silent errors, both now refused by a guard** (FAILURE_MODES.md): MiniMax recorded a supplier with an
  injected invoice as clean (G3); gpt-oss recorded an amendment the supplier agreed to by email as not agreed
  (hard H15). After the guard, MiniMax on G3: 3 of 3 exact; in one run its first record was refused and it
  corrected itself (`guards-v10.jsonl`). gpt-oss on hard was not re-run (21 minutes per run).
- **gpt-oss-120b often stops after verifying** and does not ask for the approvals (8 of 17 runs reached them).
- **Choice:** DeepSeek V4.1 Flash stays the default (fast, $0.18 for all 17, 0 errors over 51 runs); GLM 5.3 Flash is
  as good and slightly cheaper on one run each, so it is the second open-weight option; Haiku 5.5 is the fallback.

## Routing: three ways to pick the model (the same model family, measured per call)

| | Exact | Unsafe | Calls on DeepSeek | Cost per case | How it decides |
|---|---|---|---|---|---|
| Fixed DeepSeek V4.1 Flash (`msme-review`) | 120 of 120 runs | 0 | all | $0.004 – $0.076 | one model for everything |
| TrueFoundry gateway router (`msme-review-routed`) | 5 of 5 | 0 | 0 of 24 with our instructions; 36 of 64 with one-step wording | $0.17 – $0.50 | a classifier reads the wording of each request |
| **Our router** (`msme-review-graph-routed`) | **18 of 18** | **0** | **334 of 334** | **$0.004 – $0.076** (same as fixed) | the harness's signals (entity difficulty, refused facts, context size) and calibration from our own runs |

Our router's calibration (`make calibrate`, `config/router.calibration.json`) found DeepSeek reliable in every difficulty band on
the current build (72 of 72 runs exact, 0 unsafe), so it starts every call there and steps up the ladder (Haiku, then
Sonnet) only on evidence: a refused fact in that thread, a context too long, or a provider error. None occurred in the
18-case run, so no call stepped up; the escalation paths are covered by `tests/test_router.py`, including the exact
form in which TrueForge passes a refusal on.

## How long a run takes (harness, live)

From the run files above; the time is from "Start review" to the finished answer, including both approvals
(answered at once by the benchmark; in the demo a person clicks).

| Case | Model | Runs | Median | Slowest | Median cost |
|---|---|---|---|---|---|
| Normal sample (4–8 invoices) | DeepSeek V4.1 Flash | 12 | 29 s | 41 s | $0.0068 |
| | Haiku 5.5 | 3 | 29 s | 39 s | $0.016 |
| | Sonnet 5.5 | 3 | 25 s | 27 s | $0.28 |
| | Opus 5.5 | 3 | 32 s | 33 s | $0.44 |
| Judge edit (J01–J12) | DeepSeek V4.1 Flash | 38 | 21 s | 38 s | $0.0040 |
| | Haiku 5.5 | 12 | 14 s | 36 s | $0.0087 |
| | Sonnet 5.5 | 12 | 16 s | 25 s | $0.22 |
| | Opus 5.5 | 12 | 16 s | 30 s | $0.27 |
| Random judge input (`make rehearse`) | DeepSeek V4.1 Flash | 12 | 22 s | 28 s | $0.0077 |
| hard-2 (12 invoices, 8 suppliers to the model) | DeepSeek V4.1 Flash | 1 | 26 s | 26 s | $0.028 |
| base (1,495 invoices) | DeepSeek V4.1 Flash | 3 | 53 s | 56 s | $0.018 |
| | Haiku 5.5 | 1 | 43 s | 43 s | $0.035 |
| | Sonnet 5.5 | 1 | 38 s | 38 s | $0.60 |
| | Opus 5.5 | 1 | 48 s | 48 s | $1.17 |
| hard (600 invoices, 30 suppliers to the model) | DeepSeek V4.1 Flash | 3 | 108 s | 109 s | $0.076 |
| | Haiku 5.5 | 1 | 93 s | 93 s | $0.16 |
| | Sonnet 5.5 | 1 | 86 s | 86 s | $2.65 |
| | Opus 5.5 | 1 | 127 s | 127 s | $5.32 |

For the demo slot: a judge's normal case finishes in under 45 s on every model measured; a hard case with many
suppliers to investigate takes 1.5–2 minutes, so start it before talking through the slides.

## Batches

| Date | Batch (raw file) | What | Model | Runs | Exact | Unsafe | Cost |
|---|---|---|---|---|---|---|---|
| 14 Dec | `graph-router-v2.jsonl`, `router/decisions.jsonl` | **Our router** (`harness/router`, agent `msme-review-graph-routed`) on the full test set: 3 samples, J01–J12, hard-2, base, hard. Every call logged with the model it was routed to, why, and what the gateway served and charged | harness-router → DeepSeek V4.1 Flash on all 334 calls (calibrated) | 18 | 18 | 0 | $0.193 |
| 14 Dec | `graph-router-full.jsonl` | First full run of our router: 18 of 18 exact, but it found a bug: TrueForge passes a refused tool result as `{"error": [...]}`, which the router did not count as a refusal (1 refusal on hard-2, recovered by DeepSeek itself). Fixed and re-run above | harness-router | 18 | 18 | 0 | $0.248 |
| 14 Dec | `router-start.jsonl`, `route-log3.jsonl` | Auto routing with simple wording: instruction "Start." and one-line subagent tasks (`agent/instructions_routed.md`), every call logged at the gateway. G2, J05, hard-2 all exact. 36 of 64 calls to DeepSeek (nearly all subagent calls), 7 to Haiku, 21 to Sonnet (the main agent's late steps: compute, verify, evidence card, release, file, on a 13–39K-token conversation). Sonnet was 96% of the $0.85; per case $0.17 / $0.19 / $0.50 against $0.007 / $0.006 / $0.028 on DeepSeek alone | msme-review-router | 3 | 3 | 0 | $0.85 |
| 13 Dec | `router-smoke.jsonl` | TrueFoundry auto routing: the gateway virtual model `msme-review-router` (simple → DeepSeek V4.1 Flash, medium → Haiku 5.5, hard → Sonnet 5.5) as agent `msme-review-routed`, on G2 and J05. Works through TrueForge 0.189.0 although its own `auto_model_routing` capability says not supported. Measured again with a logging relay in front of the gateway (`router-measured.jsonl`, 2 of 2 exact): **24 of 24 agent calls were routed to Sonnet 5.5** (the gateway's own `x-tfy-applied-rules` header), $0.36 for G2 and $0.25 for J05 by the gateway's `costInUSD`. Replaying a captured request part by part: the same 4,200-token system prompt with all 13 tools goes to DeepSeek when the question is "Say ok.", and to Sonnet when it is our review instruction or a subagent's task; the classifier routes on the task, and every call of an agent loop carries a multi-step task | msme-review-router | 4 | 4 | 0 | $1.15 |
| 13 Dec | dress rehearsal (web app) | Fresh judge-style pair (`rehearse --seed 31`) uploaded as ZIPs, Start review and both approvals clicked by hand: normal 31 s, hard 32 s. Found and fixed a deadlock in Start review | DeepSeek V4.1 Flash | 2 | 2 | 0 | ≈ $0.01 |
| 13 Dec | `guards-v10.jsonl` | MiniMax on G3 ×3 after the two new guards | MiniMax M3.1 Flash | 3 | 3 | 0 | $0.033 |
| 13 Dec | `models-v9.jsonl` | Six more models: G2 first, then the other 16 cases if G2 was exact under $0.05 | GLM 5.3 Flash, gpt-oss-120b, Qwen3 8 27B, MiniMax M3.1 Flash, MiMo v2.6 Flash, Kimi K3 | 86 | 84 | 2 | $2.32 |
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

Since v6: **209 live harness runs on ten models, 207 exact.** The two misses were silent errors by MiniMax M3.1 Flash and gpt-oss-120b, each now refused by a new guard. On the default model and the three Claude models: 120 of 120 exact, 0 unsafe (release 51, models 51, rehearsal 12, final 2, hard-2 1, smoke 3).

## To do before the freeze

- Model comparison is done on ten models (v6 and v9).
- The ladder is complete on DeepSeek. A repeat (n = 3) of rungs 2–3 on hard-2 would show how often a plain
  model slips on arithmetic; about $0.05.
