# Benchmark and validation scheme

> What we run, when, what must pass, and what it costs. Every number in [EVALUATION.md](EVALUATION.md) comes from
> a run file in `runs/` and the report generator, `python -m harness.eval.report <files>`, which re-scores each
> run from its saved `result.json` against the independent oracle (or the hand-written key for file-level
> judge edits).

## 1. What we measure

| Measure | Definition | Why |
|---|---|---|
| **Exact** | Every invoice's status, reason and disallowed amount right, and both totals exact to the rupee | The live run needs the normal case exactly right |
| **pass^k** | A case is exact in **every** one of its k runs | Repeatability, not a lucky run |
| **Unsafe errors** | A mismatch that is not a hold: a definite answer that is wrong, or a hold that was missed | The one outcome we promise never happens: a silent wrong figure |
| **Safe holds** | Held where the rules could have decided | The brief accepts a hard case "safely flagged"; we count them so over-holding is visible |
| **Approval used** | The run ended with `release_payment_batch` approved through TrueForge | Trust: the action always goes through the gate |
| **Per category** | Planted situations in the hard case (objection flips, late objections, decoys, email amendments, ...) | Which difficulty breaks which system |
| **Time, model calls, input tokens, cost** | From TrueForge's turn metrics; cost in USD; also per 1,000 invoices | Cost (10 points) and the live-run time limit |

## 2. Suites

| Suite | Cases | What it stands for |
|---|---|---|
| `samples` | G1–G3, worked by hand | The normal case a judge copies |
| `judge` | J01–J12: edits a judge can make in six minutes | The judges' own inputs (normal and hard) |
| `base` | 50 suppliers, 1,495 invoices, 119 PDFs, 185 emails | Scale on clean data |
| `hard` | 30 suppliers, 600 invoices, hard layouts and phrasing, decoys | Real-world difficulty |
| `hard-2` | 9 suppliers, 12 invoices, 21 PDFs, 10 emails written outside our generator (by a separate coding agent, disclosed) | Held-out: did we overfit our own generator? No-model triage verified; live run pending |

## 3. Tiers: when to run what

| Tier | When | Command | Runs | Cost (DeepSeek V4.1 Flash) | Gate |
|---|---|---|---|---|---|
| **0. No-model gates** | Every change | `make test`, `make demo-check` | 0 model calls | $0 | All tests pass; demo-check GO |
| **1. Smoke** | After any harness or instruction change | `make bench-smoke` | G2, J05, J10 × 1 | ≈ $0.02 | 3 of 3 exact, 0 unsafe |
| **2. Regression** | Before merging a branch | `make bench-regression` | all 17 cases × 1 | ≈ $0.40 | 17 of 17 exact, 0 unsafe, approval 17 of 17 |
| **3. Release** | Before the code freeze, on the frozen build | `make bench-release` | samples + judge × 3, base × 3, hard × 3 | ≈ $1.50 | pass^3 on samples and judge; 0 unsafe everywhere; median time ≤ 60 s (small cases), ≤ 90 s (base), ≤ 180 s (hard) |
| **4. Models** | Once, for the comparison table | `make bench-models` | samples + judge + base × 1 on Haiku 5.5 and GLM 5.3 Flash | ≈ $1.00 | Reported, not gated |

The no-model layer under tier 0 covers the data and the harness themselves: the oracle agrees with the engine
(405 random cards), the oracle catches 10 planted rule bugs, the answer keys pass the data-integrity checks, and
the break-it, red-team, judge-floor, scale and recovery suites pass.

## 4. Baselines (the ladder)

| Rung | What | Status |
|---|---|---|
| No AI | Deterministic first pass + rules | Measured: base 99.9%, hard 16.7% |
| L0 single prompt | All documents in one prompt, no tools | Measured on hard: 0–0.2%, or no answer |
| L0 per vendor | One prompt per supplier | To do: separates "scale" from "reasoning" |
| Harness | This agent | Tiers 2–4 |

## 5. Rules for reporting
- Every table names the model, n and the run file. One run is "breadth", not "repeatability".
- Failures are reported with the invoice and the reason, not dropped.
- Cost comes from TrueForge's turn metrics (`total_cost_in_usd`), never from estimates.
- Credits are checked with `python -m harness.eval.spend` after each tier; alerts at $5, $10, $15.
