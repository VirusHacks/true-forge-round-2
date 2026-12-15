# Evaluation & Benchmark Results

> Every metric below comes from recorded live runs in `runs/*.jsonl`, re-scored against the independent
> zero-shared-code oracle (`domains/msme_43bh/oracle/oracle.py`). Costs come directly from TrueForge's turn
> metrics (`total_cost_in_usd`).

### Final round on the final `main` (15 Dec 2026)

- The judged agent was **54 of 54 exact** (DeepSeek ×3 on all 18 cases), with 0 silent errors.
- Five other models through the harness were **18 of 18 each**: GLM, MiMo, Haiku, MiniMax and Qwen.
- gpt-oss-120b was 16 of 18: one silent error on hard (2 of 600 invoices), and one run that stopped before verifying.
- Our router was 18 of 18 for $0.247, about 16% more than one fixed-DeepSeek pass ($0.213, a third of the judged
  batch); the gateway router was 3 of 3, but cost $0.82 for 3 cases.
- After the round, an independent audit's reworded injection (no words addressed to an AI) was closed and checked
  live: `cases/redteam/R1` exact on 2 of 2 runs (see §5 and `tests/test_reworded_injection.py`).
- The judge simulator was 10 of 10.
- On the 600-invoice hard case, one prompt and TrueForge alone both get **0 of 600**; the harness gets **600 of 600**
  in 63 s for $0.08.

Full tables: [RUNS.md](RUNS.md), top section.

### Reproducing These Tables Locally

`make score` needs no model and no credits. It replays the facts the agent recorded in 61 saved live runs (the
final release plus the post-audit checks, `runs/final-20261214/facts/`) through the rules, checks every citation
against the documents, and scores each against the case's expected answer: **61 / 61 exact, 0 unsafe, 19 cases,
about 12 s.** The live commands below need TrueForge and credits.

```bash
# Final round (15 Dec 2026)
uv run python -m harness.eval.report runs/final-20261214/judged.jsonl runs/final-20261214/models.jsonl
uv run python -m harness.router.report runs/final-20261214/routing-ours.jsonl --baseline runs/final-20261214/judged.jsonl

# Release & rehearsal benchmark (116 runs across DeepSeek + Claude Haiku/Sonnet/Opus)
uv run python -m harness.eval.report runs/release-v6.jsonl runs/models-v6.jsonl runs/rehearse-v7.jsonl runs/final-v7.jsonl

# Extended open-weight / gateway model comparison (86 runs across 6 additional models)
uv run python -m harness.eval.report runs/models-v9.jsonl runs/guards-v10.jsonl

# Signal-based model router vs fixed DeepSeek (18 cases including hard-2, base, hard)
uv run python -m harness.router.report runs/graph-router-v2.jsonl --baseline runs/release-v6.jsonl
```

---

## 1. Four-Rung Ablation Ladder (Same Model: `DeepSeek V4.1 Flash`)

Isolates what the harness itself contributes by holding the model constant across four rungs:

| Case | Rung 1: No AI (regex + rules) | Rung 2: Pure AI (1 prompt) | Rung 3: TrueForge Only | **Rung 4: Full Harness** | Rung 4 Time / Cost |
|---|---|---|---|---|---|
| `samples/G2` (4 inv) | 3/4 (1 unsafe, 100% cited) | 4/4 (0% cited) | 4/4 (0% cited) | **4/4 (`3/3` runs, 100% cited)** | 38 s · $0.006 |
| `hard-2` (held-out, 12 inv) | 7/12 (3 unsafe, 100% cited) | 12/12 (0% cited) | 11/12 (1 unsafe, 0% cited) | **12/12 (0 unsafe, 100% cited)** | 26 s · $0.028 |
| `hard` (30 vendors, 600 inv) | 100/600 (2 unsafe, 100% cited) | **0/600** | **0/600** (error) | **600/600 (`3/3` runs, 100% cited)** | 105 s · $0.075 |

**Takeaway:** Small cases can be answered by a single prompt (without citations or approvals), but at real volume
(`hard`, 600 invoices) both a single prompt and bare TrueForge collapse to **0 / 600**, while the full harness
delivers **600 / 600 exact** with 100% citation grounding and dual human approvals.

---

## 2. Multi-Model Benchmark, 13 Dec (v10; 10 models, 17 cases)

This is the earlier round, kept as history. The final release on the final code is in the top section and in
[RUNS.md](RUNS.md).

Suites: 3 golden samples (`G1–G3`) + 12 rubric-edit cases (`J01–J12`) + `base` (1,495 invoices) + `hard` (600 invoices).

| Model (TrueFoundry Gateway) | Runs | Exact | Unsafe | Both Approvals | Median Small | `base` | `hard` | Cost (17 cases) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **DeepSeek V4.1 Flash** *(default)* | 51 (×3) | **51 / 51** | **0** | 51 / 51 | 21 s | 53 s | 108 s | **$0.18** |
| **GLM 5.3 Flash** | 17 | **17 / 17** | **0** | 17 / 17 | 18 s | 49 s | 99 s | **$0.13** |
| **MiMo v2.6 Flash** | 17 | **17 / 17** | **0** | 16 / 17 | 66 s | 124 s | 325 s | **$0.12** |
| **Claude Haiku 5.5** *(fallback)* | 17 | **17 / 17** | **0** | 17 / 17 | 15 s | 43 s | 93 s | **$0.39** |
| **MiniMax M3.1 Flash** | 17 | 16 / 17 | 1 → 0* | 17 / 17 | 21 s | 45 s | 413 s | $0.27 |
| **Qwen3 8 27B** | 17 | **17 / 17** | **0** | 17 / 17 | 87 s | 579 s | 716 s | $0.75 |
| **gpt-oss-120b** | 17 | 16 / 17 | 1* | 8 / 17 | 45 s | 182 s | 1,270 s | $0.78 |
| **Claude Sonnet 5.5** | 17 | **17 / 17** | **0** | 17 / 17 | 16 s | 38 s | 86 s | $6.60 |
| **Claude Opus 5.5** | 17 | **17 / 17** | **0** | 17 / 17 | 16 s | 48 s | 127 s | $11.52 |
| **Kimi K3** | 1 (G2) | 1 / 1 | 0 | 1 / 1 | 89 s | — | — | $0.26 (1 case) |

*\*Both cheap-model misses (MiniMax ignoring an injected invoice on `G3`; gpt-oss marking a confirmed email
amendment as unsigned on `hard`) were turned into deterministic guards in `plugin.py`. Re-running MiniMax on `G3`
after the guard scored **3 / 3 exact** (`runs/guards-v10.jsonl`).*

**Takeaway:** The harness carries accuracy across providers. `DeepSeek V4.1 Flash` matches `Claude Opus 5.5`
(`100%` exact, `0` unsafe) at **~64× lower cost** (~$0.004 per normal case, ~$0.075 on `hard`).

---

## 3. Repeatability, Planted Categories & Unseen Inputs

- **Repeatability (`pass^3`):** `DeepSeek V4.1 Flash` passed **3 / 3** on every single one of the 17 cases
  (`51 / 51` runs exact, `0` unsafe, `runs/release-v6.jsonl`).
- **Random Unseen Judge Inputs (`make rehearse SEED=1..6`):** **12 / 12 exact** (6 normal + 6 hard), **0 unsafe**,
  both approvals (`release_payment_batch` + `file_return`) executed in all 12 runs, median **22 s** (13–28 s),
  `runs/rehearse-v7.jsonl`.
- **Held-Out Hand-Written Suite (`cases/hard-2/`):** Built completely outside `generator/` (non-keyword human
  objections, PO-only objections, email-only amendments, multi-year Udyam table, subtle injection) → **12 / 12 exact**
  in **26 s** ($0.028).
- **Planted Hard-Case Categories (100% across all release/model runs):**
  - Objection flips: **36 / 36** · Late objections: **18 / 18** · Unresolved objections: **12 / 12**
  - Decoy complaints: **60 / 60** · Email amendments: **240 / 240** · Unconfirmed email amendments: **120 / 120**
  - Multi-year certificate tables: **3,120 / 3,120** · Loose reference styles: **2,400 / 2,400**

---

## 4. Signal-Based Model Routing Results

| Configuration | Cases | Exact | Unsafe | DeepSeek Share | Total Cost |
|---|---:|---:|---:|---:|---:|
| Fixed `DeepSeek V4.1 Flash` (`msme-review`) | 18 | 18 / 18 | 0 | 100% | $0.195 |
| Gateway wording-based router (full instructions) | 2 | 2 / 2 | 0 | 0 / 24 calls | $0.61 (18–50×) |
| Gateway wording-based router (one-line wording) | 3 | 3 / 3 | 0 | 36 / 64 calls | $0.85 |
| Our calibrated router (`msme-review-graph-routed`), 13 Dec | 18 | 18 / 18 | 0 | 334 / 334 calls | $0.193 |
| Fixed DeepSeek on the final code, one pass (a third of 54 runs) | 18 | 18 / 18 | 0 | 100% | $0.213 |
| **Our calibrated router on the final code (15 Dec)** | **18** | **18 / 18** | **0** | **all on DeepSeek** | **$0.247** |

See [ROUTING.md](ROUTING.md) for the routing policy, calibration rules, and escalation tests.

---

## 5. Deterministic & Adversarial Test Suites (725 Tests, $0 Spend)

| Suite | Coverage |
|---|---|
| `tests/test_oracle_agreement.py` | 405 randomized + edge-case differential checks between `rules.py` and zero-shared-code `oracle.py` |
| `tests/test_mutation.py` | 10 / 10 planted legal/arithmetic rule bugs caught by the independent oracle |
| `tests/test_redteam.py` | 17 adversarial trust probes (verbatim grounding, cross-supplier PDF/email block, buyer-sender domain check, 10/10 injection phrasings with 0 false positives, path traversal) |
| `tests/test_breakit.py` & `test_app_api.py` | 40+ spreadsheet/judge anomaly probes (column aliases, flat ZIP upload, US dates, duplicate payments, wrong-vendor refs, renamed PDFs, credit > invoice) |
| `tests/test_domain_generality.py` | End-to-end Trade Finance LC Discrepancy (UCP 600) domain on `harness/` with zero harness edits & zero MSME leaks |
| `tests/test_scale_and_recovery.py` | 100-vendor / 2,000-invoice / 700-doc ceiling scale (sub-second graph), oversized-pack preservation, concurrent subagents, mid-review crash recovery |
| `tests/test_router.py` | Difficulty scoring, wrapped-refusal escalation, calibration monotonicity, 503 failover relay, token-boundary matching |
| `tests/test_data_integrity.py` & `test_docs_links.py` | Dataset plausibility, document round-trip checks, zero answer leakage, zero broken doc links |

---

## 6. Hardened Patterns Derived from Live Testing

Every failure mode discovered during live benchmarking was converted into a permanent deterministic safeguard:
1. **Early citation checks in `record_facts`:** Running verification checks per entity during `record_facts` lets
   subagents fix bad quotes inside their own turn instead of triggering expensive late respawns.
2. **Complete document allow-lists & inline rules in packs:** Subagents receive isolated contexts without root
   instructions; appending each entity's exact `doc_id` list and evidence rules eliminates filename guessing.
3. **PO completeness & anti-recasting guards:** Models cannot silently drop a conflicting PO or record a second
   conflicting PO as an "amendment".
4. **Fail-safe email & multi-year certificate triage:** Any vendor with late/unpaid invoices and linked emails or
   multi-year certificate tables is automatically routed to LLM inspection—preventing silent skips on novel wording.
5. **Mandatory quarantine & agreement checks:** Detected prompt injections must be quarantined, and bilaterally
   confirmed email amendments cannot be marked unsigned.
