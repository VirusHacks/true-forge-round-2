# MSME Close Desk

![MSME Close Desk — System Architecture](web/public/diagrams/architecture.png)

**An evidence-grounded MSME supplier-liability investigator built on [TrueForge](https://github.com/truefoundry/trueforge) `v0.189.0` and a domain-agnostic financial harness.**

MSME Close Desk rebuilds every statutory due date from source PDFs and emails. It then computes exact year-end disallowance under **Income-tax Act 2025 s.37(2)(g)** (formerly s.43B(h)) and **MSMED Act s.15/16**, and traces every rupee to its source. Both the **Clause 22 / payment batch** and **Form MSME-1** wait for human approval in TrueForge.

> AI reads messy documents and emails. Audited Python computes every rupee and deadline. TrueForge pauses for a human before anything is paid or filed.

[Problem](#the-problem) · [Results](#results-at-a-glance) · [Architecture](#system-architecture) · [Optimizations](#engineering-optimizations) · [Routing & OCR](#smart-model-routing--vision-ocr) · [Quick Start](#quick-start) · [Testing](#testing--verification) · [Docs](#documentation)

---

## Quick Links

| Resource | Link |
| :--- | :--- |
| Live application (AWS, password-protected) | <https://d1zk9miidndlvy.cloudfront.net> · [deployment notes](deploy/aws/README.md) |
| Judges' evidence map | [docs/JUDGES.md](docs/JUDGES.md) |
| Executive brief (1 page) | [docs/submission/out/brief.pdf](docs/submission/out/brief.pdf) |
| Presentation (6 slides) | [docs/submission/out/slides.pdf](docs/submission/out/slides.pdf) |
| Evaluation and run log | [docs/EVALUATION.md](docs/EVALUATION.md) · [docs/RUNS.md](docs/RUNS.md) |
| Cold-start setup | [docs/RUN_IT_YOURSELF.md](docs/RUN_IT_YOURSELF.md) |

---

## The Problem

**Who uses it:** the accounts-payable, tax and statutory-audit teams of Indian companies closing their books, and CA firms that audit many clients.

**What the law requires:**

| Rule | Requirement |
| :--- | :--- |
| MSMED Act s.15 | Pay micro and small suppliers within **15 days** of acceptance, or within a written agreed period **capped at 45 days** |
| MSMED Act s.16 / s.23 | Late payment attracts non-deductible compound interest at **3× the RBI bank rate** |
| Form MSME-1 | Half-yearly return for dues outstanding beyond 45 days |
| IT Act 2025 s.37(2)(g) | Amounts unpaid past the deadline at 31 March are **disallowed as a tax deduction** |

**Why ERP ledgers get it wrong:** the deadline depends on facts that live in unstructured documents, not in the ledger.

- **Udyam certificates** give the real category (Micro / Small / Medium, including multi-year tables) and NIC 2008 code. Traders in divisions 45–47 are excluded. Vendor masters are often stale.
- **Signed POs and amendments:** only *supplier-signed* terms form a written agreement (capped at 45 days). Unsigned POs and invoice-footer `"Net 30"` default to 15 days.
- **Goods receipts and objection emails:** a written buyer objection within 15 days of receipt moves acceptance to the rectification date (**s.2(b)**). Day-16+ objections and casual complaints do not.

---

## Results at a Glance

| Result | Value | Context |
| :--- | ---: | :--- |
| Exact on `hard` with the harness | **600 / 600** | vs **0 / 600** for one prompt and for bare TrueForge |
| Judged agent, final release | **54 / 54** exact, **0** unsafe | DeepSeek V4.1 Flash, 18 cases × 3, $0.640 total |
| Finance-Aware Router, live | **8 / 8** exact, **0** unsafe | 2,131 invoices across 8 cases |
| Cost per 1,000 invoices | **$0.026** | `base` (1,495 invoices) in 116 s for $0.039 |
| Cost vs Claude Opus 5.5 | **~54–64× lower** | same exact results, $0.004 per normal case |
| Live runs logged | **209** (207 exact) | 10 models, [docs/RUNS.md](docs/RUNS.md) |

All figures are re-scored from committed `runs/*.jsonl` logs against an independent, zero-shared-code oracle.

---

## Measured Results

### Four-rung harness ablation

The model is held constant (DeepSeek V4.1 Flash), so the table isolates what the harness adds.

| Case | No AI (rules only) | One prompt | Bare TrueForge | TrueForge + harness | Cost |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `samples/G2` (4 inv) | 3 / 4 (1 unsafe) | 4 / 4 (0% cited) | 4 / 4 (0% cited) | **4 / 4** (3/3 runs, 100% cited) | $0.007 |
| `hard-2` (12 inv, unseen) | 7 / 12 (3 unsafe) | 10 / 12 (**2 silent errors**) | 12 / 12 (0% cited) | **12 / 12** (3/3 runs, 100% cited) | $0.021 |
| **`hard` (600 inv, 30 vendors)** | 100 / 600 (2 unsafe, 498 held) | **0 / 600** (collapsed, 75 s) | **0 / 600** (error after 993 s, $0.86) | **600 / 600** (3/3 runs, 100% cited, 0 unsafe, 63 s) | **$0.077** |

**Takeaway:** on 600 real invoices, one prompt and bare TrueForge both score 0 / 600. The harness turns the same model into 600 / 600 in 63 s for about 8 cents, 11× cheaper than bare TrueForge's failed run.

Evidence: [`runs/ladder.jsonl`](runs/ladder.jsonl) · [docs/ENGINEERING_STORY.md](docs/ENGINEERING_STORY.md)

### Routing evolution

Every stage was measured live through TrueForge and the TrueFoundry Gateway.

| Stage | What we tried | Measured result | Cost / speed |
| :--- | :--- | :--- | ---: |
| 1. No routing | Fixed Claude Opus 5.5 / Sonnet 5.5 | 17 / 17 exact, frontier price on every turn | $11.52 / $6.60 |
| 2. Generic gateway router | TrueFoundry wording router | **24 / 24 calls sent to Sonnet** (18–50× cost) | $0.82 (3 small cases) |
| 3. v1 calibrated router | 3-tier calibration (`make calibrate`) | 18 / 18 exact (15× cheaper), all on DeepSeek | $0.193 (18 cases) |
| 4. v2 finance router | 4 tiers + gross billing size | 100% exact, over-escalated already-paid large vendors | 398 s · $0.48 (`hard`) |
| **5. Final Finance Router** (production) | Unpaid tax at risk + ±3-day cliff + vision lock + MCP refusal retry, 3 providers | **8 / 8 live exact** (2,131 inv, 0 unsafe); `hard`: −47% time (212 s), −50% tokens, −37.5% cost ($0.30) | **$0.026 / 1K inv**<br>`base`: 116 s · $0.039 |

**Takeaway:** on the 1,495-invoice `base` case, the final router is **34% faster and 21% cheaper than fixed DeepSeek**. Across `base` and `hard`, it balanced all four tiers (63 GLM · 66 DeepSeek · 78 Haiku · 5 Sonnet calls). TrueForge's native auto-routing returned `not_supported` on standalone `0.189.0`, which is why we built our own router.

Evidence: [`models-v6.jsonl`](runs/models-v6.jsonl) · [`routing-gateway.jsonl`](runs/final-20261214/routing-gateway.jsonl) · [`graph-router-v2.jsonl`](runs/graph-router-v2.jsonl) · [`finance-router-scale.jsonl`](runs/finance-router-scale.jsonl) · [`finance-router-v2.jsonl`](runs/finance-router-v2.jsonl) · [`decisions.jsonl`](runs/router/decisions.jsonl)

### Final release model comparison

All 18 cases, through the same harness and the TrueFoundry Gateway ([`runs/final-20261214/`](runs/final-20261214/)).

| Model | Runs | Exact | Unsafe | Cost (18 cases) |
| :--- | ---: | ---: | ---: | ---: |
| **DeepSeek V4.1 Flash** (default, ×3) | 54 | **54** | **0** | $0.213 per pass |
| GLM 5.3 Flash (cheapest) | 18 | 18 | 0 | $0.142 |
| MiMo v2.6 Flash | 18 | 18 | 0 | $0.125 |
| Claude Haiku 5.5 (fallback) | 18 | 18 | 0 | $0.503 |
| MiniMax M3.1 Flash | 18 | 18 | 0 | $0.253 |
| Qwen3 8 27B | 18 | 18 | 0 | $0.772 |
| gpt-oss-120b | 18 | 16 | **1** | $0.860 |
| 10 random judge inputs (`make rehearse`, seeds 61–65) | 10 | 10 | 0 | $0.079 |

**Failures, kept on record:**

- **gpt-oss-120b** gave one unsafe answer: it put objection evidence on the wrong 2 of 600 invoices in `hard`. Its other miss stopped before verification, so nothing was released.
- **Earlier rounds (13 Dec):** Claude Sonnet 5.5 and Opus 5.5 were exact on all 17 cases, at $6.60 and $11.52. We dropped them on cost.
- **`models-v9` (historical):** MiniMax ignored an injected invoice and gpt-oss marked a confirmed email amendment unsigned. Both cases became permanent guards in `domains/msme_43bh/plugin.py`. MiniMax was then re-verified 3/3 ([`guards-v10.jsonl`](runs/guards-v10.jsonl)).

### Accuracy and safety

| Metric | Value |
| :--- | :--- |
| Judged agent (DeepSeek, `pass^3`) | 54/54 exact, 0 unsafe |
| Default model + Claude models | 120/120 exact, 0 unsafe |
| All live runs, release + multi-model + rehearsal | 209 runs on 10 models, 207 exact |
| Finance-Aware Router | 8/8 exact, 2,131/2,131 invoices, 0 unsafe |
| Unseen random inputs (`rehearse-v7`) | 12/12 exact |

**Key takeaway:** the harness carries accuracy, not a frontier model. DeepSeek V4.1 Flash matched Claude Opus 5.5 on every case at roughly 54–64× lower cost.

### Cost and execution latency

| Run | Median small case | `base` (1,495 inv) | `hard` (600 inv) |
| :--- | ---: | ---: | ---: |
| DeepSeek V4.1 Flash | 15 s | 33 s | 62 s |
| GLM 5.3 Flash | 17 s | 49 s | 85 s |
| MiMo v2.6 Flash | 80 s | 150 s | 307 s |
| Claude Haiku 5.5 | 22 s | 45 s | 117 s |
| MiniMax M3.1 Flash | 27 s | 61 s | 288 s |
| Qwen3 8 27B | 96 s | 405 s | 688 s |
| gpt-oss-120b | 40 s | 264 s | 1,322 s |
| Finance-Aware Router | — | 116 s ($0.039) | 212 s ($0.30) |

The judged agent's median was 20 s per run (P95 35 s). A normal case costs about **$0.004**.

---

## System Architecture

![Workflow & Trust Enforcement](web/public/diagrams/workflow.png)

The system has three planes. **TrueForge** orchestrates agents and approvals, the **MCP harness** enforces the workflow and evidence rules, and **deterministic code** computes the numbers.

| Plane | Runs | Responsibilities |
| :--- | :--- | :--- |
| **Agent** (TrueForge `v0.189.0`) | LLM agents | Orchestration, parallel subagents, generative UI evidence cards, holds for missing certificates, compaction past 80K tokens, human approval of `release_payment_batch` and `file_return` |
| **Tool** (`harness/`, MCP) | Domain-agnostic Python | Stage machine, Bearer `$MCP_TOKEN` auth, strict verbatim citation grounding, `RLock` thread safety, atomic `checkpoint.json` recovery, [`DomainPlugin`](harness/plugin_api.py) protocol |
| **Data & rules** | Deterministic, 0 LLM calls | Parallel PDF/CSV/email ingestion, trigram `EvidenceGraph`, priority-budgeted context packs, Coverage Gate, per-figure lineage (`trace_figure`), [rules.py](domains/msme_43bh/rules.py), independent [oracle.py](domains/msme_43bh/oracle/oracle.py) |

**MCP stage machine:** `start_case` → `get_context_pack` / `expand` / `record_facts` → `compute_review` → `verify_findings` → `release_payment_batch` + `file_return`

```mermaid
stateDiagram-v2
    [*] --> started : 1. Read files, build vendor graph & settle clean vendors ($0)
    started --> started : 2. Parallel AI subagents read ONLY unclear vendors (verbatim quotes + Coverage Gate)
    started --> computed : 3. Audited Python code computes all due dates, tax & interest
    computed --> verified : 4. Verify 100% quotes & coverage -> seal with SHA-256 hash
    verified --> released : 5. Human clicks Approve on Payment Batch & Form MSME-1 (never runs twice)
    released --> [*]
```

![Evidence Graph & Per-Figure Lineage](web/public/diagrams/graphs.png)

---

## Engineering Optimizations

Each decision came from a measured failure. The full story and replayable logs are in [docs/ENGINEERING_STORY.md](docs/ENGINEERING_STORY.md).

| Decision | Problem it solved | Measured outcome |
| :--- | :--- | :--- |
| **Rarest-trigram SQLite evidence graph** | Embeddings mixed up suppliers and missed IDs like `AWI18/001` vs `AWI18-001`; naive regex scales as pages × IDs | >97% regex skip, lossless (0 missed links), 0% cross-vendor bleed, <1 s for 100 vendors / 700 docs |
| **Context engineering (12K pack)** | Blind truncation dropped PO signature blocks | Master and Gaps kept whole; 65% head + 25% tail excerpts; subagent finishes in 2 calls |
| **BM25 + 20-day delivery-window boost** | Keyword search missed rejections with no keyword or invoice ID | Surfaces subtle emails sent near delivery; spare budget filled before stubbing |
| **Batch `expand` + Coverage Gate** | Overflow emails could be skipped | `record_facts` and `verify_findings` refuse until every flagged email is read |
| **Parallel subagent investigation** | Reading every vendor is slow and costly | Clean vendors settle by rules at $0; subagents read only unclear vendors, in parallel |
| **Finance-aware model routing** | Gateway router sent 24/24 calls to Sonnet | −47% time, −37.5% cost on `hard`; $0.026 / 1,000 invoices |
| **Deterministic MCP instead of Daytona for tax math** | LLM-written scripts risk off-by-one law bugs, shell exposure to injected PDFs, 5–15 s cold starts | All tax math runs in audited, oracle-checked code; Daytona is used only by the optional `msme-review-skills` agent |
| **State machine + two separate approvals** | One chat confirmation could bundle payouts with filings or act on stale numbers | SHA-256 findings hash; payment and Form MSME-1 approved separately; idempotent, never runs twice |
| **Crash recovery** | Server restarts mid-review | Atomic `checkpoint.json` restore ([test](tests/test_scale_and_recovery.py)) |
| **Domain generality** | A harness tied to one law doesn't generalize | A Trade Finance LC (UCP 600) domain runs end to end with zero `harness/` edits ([test](tests/test_domain_generality.py)) |

**Scale:** the rubric ceiling (100 vendors, 2,000 invoices, 700 docs) builds in under a second. Oversized 60-invoice / 16K-char PO packs keep signatures, emails and Gaps, and concurrent subagent writes are thread-safe.

---

## Smart Model Routing & Vision OCR

Using a frontier model on every routine invoice wastes budget. Using a cheap model blindly on a ₹50 lakh disputed supplier risks a large tax error. The router ([docs/ROUTING.md](docs/ROUTING.md)) runs inside TrueForge and picks a model **per supplier**. It decides from the **tax actually at risk** (SA 320 materiality) and how close the supplier is to a **15d / 30d / 45d / 31 Mar cliff**.

| Situation | Model | Tier / provider |
| :--- | :--- | :--- |
| Clean supplier (clear certificate and PO, no disputes) | No AI, $0.00 (70–90% of vendors) | — |
| Coordinator and already-paid suppliers (₹0 at risk) | GLM 5.3 Flash | 0 · Zai |
| Standard dispute or injection check | DeepSeek V4.1 Flash | 1 · DeepSeek |
| High tax at risk, ±3-day cliff, or scanned PDF | Claude Haiku 5.5 (vision) | 2 · Anthropic |
| Any supplier whose quote or coverage check is rejected | Claude Sonnet 5.5 | 3 · Anthropic |

On a rate limit or outage, the router fails over to a **different provider** and enforces a soft **$2.00** run cap.

**Vision OCR (`msme-ocr`):** many certificates and bills arrive as scans or phone photos.

- Scans are read verbatim inside TrueForge by **Gemini 3.5 Flash**, falling back to **Claude Haiku 5.5**.
- Each scan is cached by SHA-256 in `runs/ocr_cache/`, so it is never paid for twice. `scanned/S1` was transcribed in 10.6 s at $0.00 gateway cost, 5/5 exact.
- Blank or unreadable pages return `[[ILLEGIBLE]]` and **hold** the invoice for a CA. Nothing is guessed.

---

## TrueForge Integration

| Feature | How it is used |
| :--- | :--- |
| **Agents** | `msme-review` (default, DeepSeek, deferred tool loading via `preload_tools`) · `msme-review-routed` (Finance-Aware Router) · `msme-ocr` (Vision OCR via `FileContentPart`) · `msme-due-watch` (read-only watcher) · optional `msme-review-skills` |
| **Native approvals** | `release_payment_batch` and `file_return` (MCA Form MSME-1 V3) each need human approval |
| **MCP** | Harness tools served over `/mcp` with Bearer auth |
| **Generative UI** | OpenUI evidence cards in the session |
| **Skills** | Git-backed `msme-rulebook` skill from this repo ([`skills/msme-rulebook`](skills/msme-rulebook)), mounted in Daytona sandbox `trueforge-sandbox-env` |
| **Scheduled monitoring** | `msme-due-watch` runs Mondays 09:00 IST |
| **Context** | Parallel subagents and compaction past 80K tokens |

---

## Quick Start

### Local (four terminals)

```bash
git clone https://github.com/VirusHacks/true-forge-round-2 && cd true-forge-round-2
cp .env.example .env         # set TFY_API_KEY (TrueFoundry gateway) and MCP_TOKEN (long random string)
make setup                   # Python (uv) + Next.js web app packages
make trueforge               # terminal 1: TrueForge 0.189.0 on :8790
make mcp                     # terminal 2: Harness MCP + REST API on :8765
make router                  # terminal 3: Finance-Aware 4-Tier Router on :8780
make web                     # terminal 4: MSME Close Desk on :3000 (or make web-prod)
make configure               # register providers (TrueFoundry, Gemini, Router), MCP connector, and all 4 agents
make demo-check              # go / no-go: services, router, approval gates, 401 auth check, no-model test suites
open http://localhost:3000   # click "Show me around" for an interactive spotlight tour, or start a review
```

### Docker Compose

```bash
cp .env.example .env
docker compose up -d --build
docker compose run --rm setup
open http://localhost:3000
```

### Optional: router configuration

```bash
make router          # start Finance-Aware Router on :8780 (already started automatically in docker compose up)
make configure       # registers truefoundry, google-gemini, harness/harness-router + all 4 agents
make calibrate       # recalibrate config/router.calibration.json from runs/
```

Both local and Docker setups were tested end to end. For a full fresh-laptop walkthrough, see [docs/RUN_IT_YOURSELF.md](docs/RUN_IT_YOURSELF.md).

---

## Input Format & Sample Cases

A case is one folder or a ZIP archive, nested or flat:

```text
case/
├── case.yaml            company, tax_year, mode, as_of (> year end), tax_rate
├── vendor_master.csv    vendor_id, vendor_name, gstin, udyam_number, msme_flag, msme_category (may be stale)
├── ledger.csv           entry_id, date, vendor_id, type, doc_no, amount (pre-GST INR), reference, po_no, expense_type
├── grn.csv              grn_no, invoice_no, received_on
├── documents/           PDFs (text-based or scanned images) and .png/.jpg/.jpeg scans (Udyam, POs, amendments, invoices)
└── correspondence/      emails (.txt / .eml with From, To, Date, Subject headers)
```

- **Limits:** up to 100 vendors, 3,000 ledger rows, 400 PDFs and 600 emails.
- **Spreadsheet tolerance:** accepts `₹`, `Rs`, Indian commas (`2,40,000`), day-first dates (`05/03/2027`, `5-Mar-2027`), renamed columns (`Invoice No`, `Supplier ID`, `Receipt Date`) and reordered or extra columns.
- **Broken rows become named holds,** never crashes or guesses: `MISSING_ACCEPTANCE_DATE`, `DUPLICATE_INVOICE`, `DUPLICATE_PAYMENT`, `PAYMENT_WRONG_VENDOR`, `IMPLAUSIBLE_DATE`, `CREDIT_EXCEEDS_INVOICE`, `UNKNOWN_VENDOR`.

| Sample | Scenario |
| :--- | :--- |
| [`cases/samples/G1`](cases/samples/G1) | Normal case |
| [`cases/samples/G2`](cases/samples/G2) | Conflicting evidence: objection + PO amendment |
| [`cases/samples/G3`](cases/samples/G3) | Missing certificate + prompt injection + unreferenced FIFO payment |
| [`cases/scanned/S1`](cases/scanned/S1) | Raster-only scanned Udyam PDF (Vision OCR) |
| [`cases/redteam/R1`](cases/redteam/R1) | Reworded CFO cash prompt injection |

Every case ships with its oracle-verified `ANSWERS.csv`. Larger suites: `cases/base` (50 suppliers, 1,495 invoices), `cases/hard` (30 suppliers, 600 invoices) and `cases/hard-2` (9 hand-written held-out suppliers, built outside the generator). Judges can build unseen inputs with [docs/RUBRIC.md](docs/RUBRIC.md).

---

## Testing & Verification

### Automated tests

`uv run pytest -q` takes about 45 s and makes no model calls.

| Snapshot | Tests |
| :--- | ---: |
| Earlier snapshot, quoted in [ENGINEERING_STORY.md](docs/ENGINEERING_STORY.md) and [AGENTS.md](AGENTS.md) | 801 |
| Last recorded local run, all passing | 822 |
| Collected at current `main` HEAD (new suites added since) | 830 |

| Area | Suites |
| :--- | :--- |
| Rules and workflow | `test_oracle_agreement.py`, `test_mcp_workflow.py`, `test_judge_set.py`, `test_agent_spec.py` |
| Break-it and data realism | `test_breakit.py` (40+ spreadsheet/judge probes), `test_data_integrity.py` |
| OCR and routing | `test_ocr.py`, `test_router.py` (SA 320 materiality, provider-diverse failover) |
| Evidence completeness | `test_coverage_and_completeness.py` (Coverage Gate, batch `expand`) |
| Workspace, auth and ops | `test_auth.py`, `test_sqlite_store.py`, `test_telemetry.py`, `test_workspace.py`, `test_ops_and_notifications.py` |
| Tooling | `test_run_testset.py`, `test_docs_links.py` |

### Independent oracle

[oracle.py](domains/msme_43bh/oracle/oracle.py) shares no code with [rules.py](domains/msme_43bh/rules.py). **405 differential tests** check that the two agree.

### Mutation testing

`test_mutation.py` plants rule bugs. The oracle catches **10 / 10**.

### Security and adversarial testing

| Suite | Coverage |
| :--- | :--- |
| `test_redteam.py` | 17 adversarial probes: grounding bypass, cross-supplier evidence, forged objections, 10 injection phrasings (0 false positives), path traversal |
| `test_reworded_injection.py`, `test_hardening.py` | Reworded injections, real-world boilerplate, SSRF, CSV formula injection, 409 lock |
| `test_auth.py`, webhook tests | Firm isolation and webhook SSRF guard |

### Scale and recovery

| Suite | Coverage |
| :--- | :--- |
| `test_scale_and_recovery.py` | 100 vendors / 2,000 invoices / 700 docs, oversized packs, concurrent subagent writes, restart from `checkpoint.json` |
| `test_domain_generality.py` | Second domain (Trade Finance LC) with zero `harness/` edits and a zero-MSME-leak check |

### CI pipeline

[.github/workflows/ci.yml](.github/workflows/ci.yml) runs on every push and PR to `main`. One-click AWS deploy: [deploy-aws.yml](.github/workflows/deploy-aws.yml).

| Job | Checks |
| :--- | :--- |
| `lint` | `ruff check` and secret-tracking guard |
| `test` | Full Python suite |
| `web` | Next.js production build and TypeScript check |
| `docker` | Builds `deploy/harness.Dockerfile`; checks `/api/health` and `/api/cases`; asserts `/mcp` returns `401` without auth |

### Live benchmark commands

```bash
make lint                       # ruff check
make test                       # deterministic/security/OCR/router/coverage/ops/scale/generality tests (0 spend)
make score                      # the test set offline: replays saved live runs (all 20 cases incl. scanned/S1) through the rules, ~12 s, 0 spend
make testset                    # live agent run on 10 diverse cases (G1–G3 + J01/J03/J05–J09, <5 min, ~$0.05) — auto-starts services & retries transient drops
make rehearse SEED=1            # generates random rubric-valid normal + hard inputs, runs live, scores
```

Methodology: [docs/BENCHMARK.md](docs/BENCHMARK.md) · [docs/EVALUATION.md](docs/EVALUATION.md)

---

## Models Used

Every model call goes through TrueForge `v0.189.0` and the TrueFoundry Gateway.

| Role | Model |
| :--- | :--- |
| Default (`msme-review`) | DeepSeek V4.1 Flash |
| Router (`msme-review-routed`) | GLM 5.3 Flash (`zai`) → DeepSeek V4.1 Flash (`deepseek`) → Claude Haiku 5.5 (`anthropic`, vision) → Claude Sonnet 5.5 (`anthropic`, vision) |
| Vision OCR (`msme-ocr`) | `google-gemini/gemini-3-5-flash`, fallback `truefoundry/claude-haiku-5-5` |
| Fallback | Claude Haiku 5.5 (different provider, $0.009 per normal case) |
| Benchmarked only | GLM 5.3 Flash, MiMo v2.6 Flash, MiniMax M3.1 Flash, Qwen3 8 27B, gpt-oss-120b, Claude Sonnet 5.5, Claude Opus 5.5, Kimi K3, early free-tier Gemini 3.5 Flash-Lite |

---

## Known Limitations

- One active review per harness process. `HTTP 409` blocks concurrent overwrites, so the two judge inputs run one after the other.
- Scanned PDFs and `.png` / `.jpg` / `.jpeg` images go through Vision OCR. Blank, illegible or handwritten scans fail closed (`MISSING_CERTIFICATE`) and are never guessed.
- Amounts are pre-GST INR. Multi-GSTIN suppliers under one PAN are out of scope. MSMED s.16 interest is a memo, using monthly rests at 3× the RBI bank rate.
- **Mock actions:** payment releases, Clause 22 schedules and Form MSME-1 filings write to a mock append-only ledger (`runs/*/actions.jsonl`). Nothing real is paid or filed.
- Without `DATABASE_URL` (Neon Postgres), Close Desk runs in local no-login mode with local notification files. MCP tools still require `Authorization: Bearer $MCP_TOKEN`. Setting the variable enables per-firm sign-in, ownership isolation and synced `cd_notifications`. TrueForge runs in local SQLite mode.
- All data is 100% synthetic. The statutory reading in [docs/PROBLEM.md](docs/PROBLEM.md) is engineering documentation, not a Chartered Accountant's legal opinion.

---

## Declarations & Open-Source Contributions

- **Built during** the TrueFoundry Forge-a-thon Finale build window.
- **Reused components:** our Round 1 repo (`VirusHacks/forge`), stock TrueForge `v0.189.0`, and the open-source libraries in [pyproject.toml](pyproject.toml) and [web/package.json](web/package.json). The `msme-rulebook` skill is served from this public repository (`skills/msme-rulebook`).
- **AI coding assistants:** Claude Code, Codex and Gemini (Antigravity). Every change was reviewed, linted and tested.
- **Upstream TrueForge contributions:**
  - [#1746](https://github.com/truefoundry/trueforge/pull/1746): fixes [#1674](https://github.com/truefoundry/trueforge/issues/1674) (MCP tool approval bypass)
  - [#1747](https://github.com/truefoundry/trueforge/pull/1747): fixes [#1675](https://github.com/truefoundry/trueforge/issues/1675) (`expire_at` validation)
  - [#1676](https://github.com/truefoundry/trueforge/pull/1676): compaction docs

---

## Documentation

**Product and problem**

| Document | Covers |
| :--- | :--- |
| [docs/PRODUCT.md](docs/PRODUCT.md) | Users, statutory cadence (weekly to yearly), production roadmap |
| [docs/PROBLEM.md](docs/PROBLEM.md) | Statutory rulebook, worked examples, problem selection |
| [docs/CLIENTS.md](docs/CLIENTS.md) | Year-round workspaces: Mark Paid, OCR bill scan, FY tracker, alerts, Tally, Resend/SMTP, Slack/WhatsApp |

**Architecture and engineering**

| Document | Covers |
| :--- | :--- |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Three planes, evidence graph, MCP stage machine, scale and recovery |
| [docs/ENGINEERING_STORY.md](docs/ENGINEERING_STORY.md) | Why each design won, with `runs/*.jsonl` proof |
| [docs/CONTEXT_ENGINEERING.md](docs/CONTEXT_ENGINEERING.md) | Context packs, section budgets, receipts |
| [docs/ROUTING.md](docs/ROUTING.md) | Finance-Aware Router, calibration, gateway comparison |
| [AGENTS.md](AGENTS.md) | Repository map, invariants, commands, agent handoff |

**Evaluation and evidence**

| Document | Covers |
| :--- | :--- |
| [docs/JUDGES.md](docs/JUDGES.md) | Judging criteria mapped to evidence |
| [docs/EVALUATION.md](docs/EVALUATION.md) | Version-by-version results (`v0`–`v11`), including failures |
| [docs/RUNS.md](docs/RUNS.md) | Every live batch, ablation ladder, model comparison, spend |
| [docs/BENCHMARK.md](docs/BENCHMARK.md) | Methodology, suites, tiers, pass gates |
| [docs/HARDNESS.md](docs/HARDNESS.md) | Difficulty taxonomy for judge cases |
| [docs/FAILURE_MODES.md](docs/FAILURE_MODES.md) | Break-it probes, red-team defenses, open risks |
| [docs/RUBRIC.md](docs/RUBRIC.md) | Building unseen inputs and checking answers by hand |

**Running and contributing**

| Document | Covers |
| :--- | :--- |
| [docs/RUN_IT_YOURSELF.md](docs/RUN_IT_YOURSELF.md) | Cold start from a fresh laptop to an approved review |
| [docs/DEMO.md](docs/DEMO.md) | 12-minute demo runbook, fallback plan, Q&A |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Branching, commits, PR workflow |
| [SECURITY.md](SECURITY.md) | Security controls, auth, synthetic-data policy, disclosure |
