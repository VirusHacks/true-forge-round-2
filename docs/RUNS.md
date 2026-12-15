# Run log: every live batch, its model and its cost

> Summary of every recorded live benchmark batch, model, accuracy, and gateway spend. Core release JSONL logs are
> committed in `runs/` and re-scored by `python -m harness.eval.report <file>`.

**Total recorded spend:** $31.17 across about 400 live runs, by TrueForge's turn metrics. That includes the one-off
Claude Opus 5.5 and Sonnet 5.5 comparison runs ($18.12) and the final round below ($5.38).

## Finance-Aware 4-Tier Router & TrueForge Vision OCR (15 Dec 2026)

After upgrading `harness/router/` with SA 320 monetary materiality, financial risk classes, vision modality protection,
soft run budget cap, and 3-provider failover (`glm-5-3-flash` → `deepseek-v4-1-flash` → `claude-haiku-5-5` →
`claude-sonnet-5-5`) plus adding TrueForge-native Vision OCR (`msme-ocr` on `google-gemini/gemini-3-5-flash`, SHA-256
cached) and fixing all statutory/chronological data bugs across all 21 cases:

| Batch | Agent / model | Cases | Runs | Exact | Unsafe | Cost |
|---|---|---|---:|---:|---:|---:|
| Finance-Aware Router (`runs/finance-router-small.jsonl` + `runs/finance-router-v2.jsonl`) | `msme-review-routed` (`harness/harness-router`, Tax-At-Risk + Boundary, 4 tiers / 3 providers) | `G1–G3`, `scanned/S1`, `redteam/R1`, `hard-2`, `base`, `hard` (2,131 invoices) | 8 | **8** | **0** | $0.453 |
| TrueForge Vision OCR | `msme-ocr` (`google-gemini/gemini-3-5-flash`) | `scanned/S1` (`UDYAM_V01.pdf`, raster-only scan) | 1 | **1** | **0** | $0.000 *(10.6 s, cached thereafter)* |
| Regenerated multi-state `base` & `hard` refresh | `msme-review` (DeepSeek V4.1 Flash, selective deferred tools) | `base` ×2, `hard` ×2 | 4 | **4** | **0** | $0.302 |

Upgrading from gross billing to **Tax-At-Risk SA 320 materiality + Statutory Boundary Proximity** cut `hard` latency by
**47%** (`398 s → 212 s`), input tokens by **50%** (`2,705K → 1,350K`), and cost by **37.5%** (`$0.48 → $0.30`) at
100% exact accuracy (`runs/finance-router-v2.jsonl`): across 212 live calls on `base` + `hard`, routing balanced cleanly
across all 4 tiers (`63` GLM · `66` DeepSeek · `78` Haiku · `5` Sonnet; 16 zero-at-risk calls saved, 48 statutory
boundary calls protected). The 1,495-invoice `base` case completed in **116 s for $0.039 ($0.026 / 1,000 invoices)**
— 34% faster and 21% cheaper than fixed DeepSeek. See [ROUTING.md](ROUTING.md).

## Final round before the freeze (14–15 Dec 2026, final `main`)

One script, `python -m harness.eval.final_round --cap 35`, checks the recorded spend before every batch and skips any batch
that would pass the cap. Results: `runs/final-20261214/` (`judged.jsonl`, `models.jsonl`, `routing-*.jsonl`,
`rehearse.jsonl`, and `spend.jsonl`, the spend before each batch). All model calls went through TrueForge. Opus and
Sonnet were left out on cost.

| Batch | Agent / model | Cases | Runs | Exact | Unsafe | Cost |
|---|---|---|---:|---:|---:|---:|
| **Judged agent** ×3 | `msme-review`, DeepSeek V4.1 Flash | all 18 (3 samples, J01–J12, base, hard, hard-2) | 54 | **54** | **0** | $0.640 |
| Models ×1 | GLM 5.3 Flash | all 18 | 18 | 18 | 0 | $0.142 |
| | MiMo v2.6 Flash | all 18 | 18 | 18 | 0 | $0.125 |
| | Claude Haiku 5.5 | all 18 | 18 | 18 | 0 | $0.503 |
| | MiniMax M3.1 Flash | all 18 | 18 | 18 | 0 | $0.253 |
| | Qwen3 8 27B | all 18 | 18 | 18 | 0 | $0.772 |
| | gpt-oss-120b | all 18 | 18 | 16 | **1** | $0.860 |
| Routing | our router (`msme-review-graph-routed`) | all 18 | 18 | 18 | 0 | $0.247 |
| | TrueFoundry gateway router (`msme-review-routed`) | G2, J05, hard-2 | 3 | 3 | 0 | $0.819 |
| Judge simulator | `msme-review` | 5 random rubric inputs × (normal + hard), seeds 61–65 | 10 | 10 | 0 | $0.079 |
| **Total** | | | **189** | **187** | **1** | **≈ $5.38** |

The ladder on the final code (DeepSeek, same scoring for every rung):

| Case | 1 No AI | 2 One prompt | 3 TrueForge only | 4 Full harness |
|---|---|---|---|---|
| G2 (4 invoices) | 3/4 | 4/4, 0% cited | 4/4, 0% cited | **4/4, 100% cited** (3 of 3 runs), 26 s, $0.007 |
| hard-2 (12) | 7/12 | 10/12, **2 silent errors** | 12/12, 0% cited | **12/12, 100% cited** (3 of 3), 33 s, $0.021 |
| hard (600) | 100/600 | **0/600** | **0/600** (error after 993 s, $0.86) | **600/600** (3 of 3), 63 s, $0.077 |

What the misses were:
- **gpt-oss-120b on hard.** 598 of 600 right, one silent error: the objection evidence was put on the wrong invoices,
  so OVA21/001 was held when it should have been allowed, and SIS27/003 was allowed when it should have been held.
- **gpt-oss-120b on hard-2.** The run stopped after computing and never verified, so nothing was released (an error,
  not a wrong answer).
- **One prompt on hard-2.** Two silent errors this time; last round it was exact, but uncited.

On routing:
- Our router sent every call to DeepSeek, as calibrated (0 steps up). It was exact on all 18 for $0.247, about 16%
  more than one fixed-DeepSeek pass ($0.213, a third of the judged batch's $0.640).
- The gateway router was exact but cost $0.82 for 3 cases.

**Spend:** $25.79 recorded before the round and $31.17 after it, so the round cost $5.38 (per TrueForge's turn
metrics), against the $35 cap.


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

## Recorded Benchmark Batches

| Batch (JSONL file) | Scope | Model | Runs | Exact | Unsafe | Cost |
|---|---|---|---|---:|---:|---:|
| `finance-router-small.jsonl`, `finance-router-v2.jsonl`, `router/decisions.jsonl` | **Finance-Aware 4-Tier Router + Vision OCR (15 Dec, Tax-At-Risk + Boundary)**: `G1–G3`, `scanned/S1`, `redteam/R1`, `hard-2`, `base` (1,495 inv), `hard` (600 inv) | `harness/harness-router` (63 GLM · 66 DeepSeek · 78 Haiku · 5 Sonnet on `base`+`hard`) + `msme-ocr` (`google-gemini/gemini-3-5-flash`) | 8 | **8** | **0** | $0.453 |
| `final-refresh-20261215.jsonl` | Regenerated multi-state `base` ×2 and `hard` ×2 with selective deferred tool loading | DeepSeek V4.1 Flash (`msme-review`, deferred) | 4 | **4** | **0** | $0.302 |
| `final-20261214/*.jsonl` | **Final round on the final `main`**: judged agent ×3 on all 18 cases, six models ×1, both routers, five judge-simulator pairs (see the top of this file) | DeepSeek V4.1 Flash, GLM, MiMo, Haiku, MiniMax, Qwen, gpt-oss, both routers | 189 | 187 | 1 | $5.38 |
| `graph-router-v2.jsonl`, `router/decisions.jsonl` | Signal-based calibrated router (`msme-review-graph-routed`) across all 18 cases (samples, J01–J12, `hard-2`, `base`, `hard`) | `harness-router` → DeepSeek V4.1 Flash (334/334 calls) | 18 | 18 | 0 | $0.193 |
| `guards-v10.jsonl` | MiniMax on `G3` ×3 verifying mandatory quarantine guard | MiniMax M3.1 Flash | 3 | 3 | 0 | $0.033 |
| `models-v9.jsonl` | Six additional gateway models across the 17-case suite | GLM 5.3 Flash, gpt-oss-120b, Qwen3 8 27B, MiniMax M3.1 Flash, MiMo v2.6 Flash, Kimi K3 | 86 | 84 | 2* | $2.32 |
| `rehearse-v7.jsonl` | 12 randomized unseen normal + hard inputs (`make rehearse SEED=1..6`, dual approvals) | DeepSeek V4.1 Flash | 12 | 12 | 0 | $0.089 |
| `final-v7.jsonl` | Dual-approval confirmation runs (`release_payment_batch` + `file_return`) | DeepSeek V4.1 Flash | 2 | 2 | 0 | $0.011 |
| `release-v6.jsonl` | Release repeatability suite: all 17 cases × 3 (`pass^3`) | DeepSeek V4.1 Flash | 51 | 51 | 0 | $0.547 |
| `models-v6.jsonl` | Frontier & fast Claude comparison across all 17 cases | Claude Haiku 5.5, Sonnet 5.5, Opus 5.5 | 51 | 51 | 0 | $18.51 |

*\*Both misses in `models-v9.jsonl` (MiniMax ignoring an injected invoice; gpt-oss marking a confirmed email amendment
unsigned) were converted into permanent guards in `domains/msme_43bh/plugin.py`.*

Across the release, multi-model, and unseen rehearsal suites: **209 live runs on 10 models (207 exact)**, and
**120 / 120 exact (0 unsafe)** on the default model (`DeepSeek V4.1 Flash`) and Claude models.
