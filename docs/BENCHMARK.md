# Benchmark & Validation Scheme

> What the benchmark measures, which suites exist, how release gates work, and how every table in
> [EVALUATION.md](EVALUATION.md) and [RUNS.md](RUNS.md) is reproduced from committed JSONL logs in `runs/`.

---

## 1. Metrics

| Metric | Definition | Why It Matters |
|---|---|---|
| **Exact** | Every invoice's status, reason, and disallowed amount matches the oracle, and both totals are exact to the rupee | Guarantees zero silent rupee discrepancies |
| **pass^k** | A case is exact in **every one** of its `k` repeated runs | Proves repeatability, not a single lucky run |
| **Unsafe errors** | Any mismatch that is not a safe hold (a definite wrong figure, or a missed hold) | Primary safety target: must remain **0** |
| **Safe holds** | Holding an invoice that the rules could have decided | Tracked separately so over-holding is visible |
| **Approval used** | Both `release_payment_batch` and `file_return` paused for TrueForge approval | Confirms consequential actions never bypass the gate |
| **Per-category score** | Accuracy broken down by planted difficulty (objection flips, decoys, email amendments, multi-year tables, reference styles) | Shows exactly which reasoning task breaks each system |
| **Time, tokens, cost** | Measured from TrueForge turn metrics (`total_cost_in_usd`) + cost per 1,000 invoices | Validates production efficiency |

---

## 2. Benchmark Suites

| Suite | Contents | Purpose |
|---|---|---|
| `cases/samples/` | `G1`, `G2`, `G3` (hand-worked) | Core normal, conflicting-evidence, and missing/unsafe baselines |
| `cases/judge/` | `J01–J12` | Realistic spreadsheet, email, and document edits |
| `cases/base/` | 50 suppliers, 1,495 invoices, 119 PDFs, 185 emails | High-volume scale on clean records |
| `cases/hard/` | 30 suppliers, 600 invoices | Realistic document layout diversity, natural-language objections, decoys, email amendments |
| `cases/hard-2/` | 9 suppliers, 12 invoices, 21 PDFs, 10 emails | Held-out hand-written suite built completely outside `generator/` (verified **12/12 exact** live) |
| `cases/redteam/R1/` | G3 with reworded CFO cash payment claim | Adversarial injection test with zero AI-addressed keywords (verified **5/5 exact** live) |
| `cases/scanned/S1/` | G1 with raster-only scanned `UDYAM_V01.pdf` (0 selectable text) | End-to-end TrueForge Vision OCR (`msme-ocr`) + Vision routing showcase (verified **5/5 exact** live) |
| `make rehearse SEED=n` | Random rubric-valid normal + hard pair per seed | Unseen randomized inputs scored against the independent oracle |

---

## 3. Validation Tiers

| Tier | When to Run | Command | Scope | Pass Gate |
|---|---|---|---|---|
| **0. No-model CI** | Every commit / PR | `make lint && make test` | 786 unit, oracle, mutation, red-team, OCR, hardening, generality, scale & router tests ($0) | 100% green |
| **1. Smoke** | After instruction or tool edits | `make bench-smoke` | `G2`, `J05`, `J10` × 1 (~$0.02) | 3/3 exact, 0 unsafe |
| **2. Regression** | Before merging major changes | `make bench-regression` | All 17 core cases × 1 (~$0.18) | 17/17 exact, 0 unsafe, approvals 17/17 |
| **3. Release** | Release verification | `make bench-release` | All 17 core cases × 3 (~$0.55 on DeepSeek) | `pass^3` on all cases, 0 unsafe |
| **4. Multi-model** | Model & router comparison | `make bench-models` | Same 17 cases across gateway models | Full accuracy/speed/cost matrix |

---

## 4. Reporting Rules

- Every published table names the model, run count `n`, and raw JSONL file under `runs/`.
- Failures and unsafe errors are always reported alongside the guard added to prevent them.
- All costs come directly from TrueForge turn metrics (`python -m harness.eval.spend`), never estimates.
