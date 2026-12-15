# MSME Close Desk

![MSME Close Desk — System Architecture](web/public/diagrams/architecture.png)

> **An evidence-grounded MSME supplier-liability investigator built on [TrueForge](https://github.com/truefoundry/trueforge) (`v0.189.0`) and a domain-agnostic financial harness.**
> Rebuilds every statutory due date from source PDFs and emails, computes exact year-end disallowance under **Income-tax Act 2025 s.37(2)(g)** (formerly **s.43B(h)**) and **MSMED Act s.15/16**, traces every rupee to its source, and gates both the **Clause 22 / payment batch** and **Form MSME-1** behind human approval in TrueForge.

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![TrueForge 0.189.0](https://img.shields.io/badge/TrueForge-0.189.0-6366F1)](https://github.com/truefoundry/trueforge)
[![Tests: 801 passing locally](https://img.shields.io/badge/Tests-801%20passing%20locally-16A34A)](#verification-and-ci)
[![Final release: 54/54 exact](https://img.shields.io/badge/Final%20release-54%2F54%20exact%20%7C%200%20unsafe-0EA5E9)](docs/RUNS.md)
[![Synthetic Data Only](https://img.shields.io/badge/Data-100%25%20Synthetic-F59E0B)](SECURITY.md)

[Quick Links](#quick-links) · [The Problem](#the-problem-and-who-uses-it) · [Measured Results](#measured-results) · [Optimization Journey](#optimization-journey--key-decisions) · [Smart Routing & OCR](#smart-model-routing--reading-scanned-bills) · [Architecture](#how-it-works) · [Quick Start](#quick-start) · [Input Card](#input-card) · [Test Set](#test-set--verification) · [Docs](#documentation)

---

## Quick Links

| Artifact | Location | What's inside |
| :--- | :--- | :--- |
| Judges' Evidence Map | [docs/JUDGES.md](docs/JUDGES.md) | Criterion-by-criterion proof mapped to files, tests, and live sessions |
| Optimization Journey | [docs/ENGINEERING_STORY.md](docs/ENGINEERING_STORY.md) | Why each design won (retrieval, routing, Daytona, state machine) + GitHub `runs/*.jsonl` proof |
| 1-Page Executive Brief | [docs/submission/out/brief.pdf](docs/submission/out/brief.pdf) | Concise summary auto-populated from verified `runs/*.jsonl` files |
| 6-Slide Presentation Deck | [docs/submission/out/slides.pdf](docs/submission/out/slides.pdf) | Finale deck built directly from recorded run metrics |
| 12-Minute Demo Runbook | [docs/DEMO.md](docs/DEMO.md) | Minute-by-minute live demo flow, fallback plan, and judge Q&A |
| Cold-Start Setup Guide | [docs/RUN_IT_YOURSELF.md](docs/RUN_IT_YOURSELF.md) | Step-by-step from a fresh laptop to an approved review |
| Test-Case Rubric | [docs/RUBRIC.md](docs/RUBRIC.md) | How judges build unseen inputs and compute answers by hand |
| Complete Run Log | [docs/RUNS.md](docs/RUNS.md) | All 209 live runs across 10 models, 4-rung ladder, and costs |
| Product & Cadence Guide | [docs/PRODUCT.md](docs/PRODUCT.md) | Users, statutory calendar (weekly → yearly), and production roadmap |
| Finance-Aware Model Router | [docs/ROUTING.md](docs/ROUTING.md) | 4-tier SA 320 materiality + risk-class + Vision + refusal router (`8/8` live cases exact, 3 providers) |
| Year-Round Client Workspaces | [docs/CLIENTS.md](docs/CLIENTS.md) | 1-click Mark Paid, Vision OCR bill scan, 12-month FY tracker, Neon alerts bell, Tally, Resend/SMTP & Slack/WhatsApp |
| Live Deployment (AWS, password-protected) | <https://d1zk9miidndlvy.cloudfront.net> (the app and TrueForge) | How it is deployed: [deploy/aws/README.md](deploy/aws/README.md) |
| Agent Handoff Guide | [AGENTS.md](AGENTS.md) | Repository map, engineering invariants, and command reference |

---

## The Problem and Who Uses It

**User:** The accounts-payable, tax, or statutory audit team of an Indian company closing its books (and CA firms auditing multiple clients).

**Task:** Under **MSMED Act s.15**, a buyer must pay micro and small suppliers within **15 days** of acceptance, or within a written agreed period **capped at 45 days**. Late payments attract non-deductible compound interest at **3× the RBI bank rate** (**s.16 / s.23**), require half-yearly **Form MSME-1** reporting when overdue beyond 45 days, and—under **Income-tax Act 2025 s.37(2)(g)** (formerly **s.43B(h)**)—are **disallowed as a tax deduction** if unpaid past deadline at 31 March.

**Why ERP ledgers get it wrong:** Legal deadlines depend on facts spread across unstructured documents:
1. **Udyam Registration Certificates** — real category (Micro / Small / Medium, including multi-year classification tables) and NIC 2008 codes (traders in divisions 45–47 are excluded). Vendor masters are frequently stale.
2. **Signed Purchase Orders & Amendments** — only *supplier-signed* terms establish a written agreement (capped at 45 days); unsigned POs and invoice-footer `"Net 30"` text default to 15 days.
3. **Goods Receipts & Objection Emails** — a buyer's written objection within 15 days of receipt shifts acceptance to the supplier's rectification date (**s.2(b)**); day-16+ objections and casual complaints do not.

**Design thesis:** *AI reads messy documents and emails; audited Python code computes every rupee and deadline; TrueForge pauses for human approval before releasing payments or filing Form MSME-1.*

| ![600/600 Exact](https://img.shields.io/badge/600%20%2F%20600-EXACT-16A34A?style=for-the-badge) | ![Cost](https://img.shields.io/badge/%240.026-PER%201%2C000%20INVOICES-2563EB?style=for-the-badge) | ![Savings](https://img.shields.io/badge/64x-CHEAPER%20THAN%20OPUS-7C3AED?style=for-the-badge) | ![Safety](https://img.shields.io/badge/0-UNSAFE%20ERRORS-0D9488?style=for-the-badge) |
| :---: | :---: | :---: | :---: |
| vs **`0 / 600`** without our harness | `base` (1,495 inv) in **116 s · $0.039** | Flash models match Opus (`54/54`) | across **2,131** live inv & **801** tests |

---

## Measured Results

Every figure below is re-scored from committed `runs/*.jsonl` logs against an **independent zero-shared-code oracle** ([docs/RUNS.md](docs/RUNS.md), [docs/EVALUATION.md](docs/EVALUATION.md)).

### 1. Value of the Harness — Same Model (`DeepSeek V4.1 Flash`), Four Rungs ([`runs/ladder.jsonl`](runs/ladder.jsonl))

| Case | No AI (rules only) | Pure AI (1 prompt) | Bare TrueForge | **TrueForge + Our Harness** | Cost |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `samples/G2` (4 inv) | 3/4 (1 unsafe) | 4/4 (0% cited) | 4/4 (0% cited) | **4/4** (`3/3`, **100% cited**) | **$0.007** |
| `hard-2` (12 inv, unseen) | 7/12 (3 unsafe) | 10/12 (2 silent errors) | 12/12 (0% cited) | **12/12** (`3/3`, **100% cited**) | **$0.021** |
| **`hard` (30 vendors, 600 inv)** | 🟠 100/600 (2 unsafe) | ![0/600](https://img.shields.io/badge/0%2F600-Collapsed-DC2626?style=flat-square) | ![0/600](https://img.shields.io/badge/0%2F600-993s%20%7C%20%240.86-DC2626?style=flat-square) | ![600/600](https://img.shields.io/badge/600%2F600%20EXACT-100%25%20Cited%20%7C%2063s-16A34A?style=flat-square) | ![0.077](https://img.shields.io/badge/%240.077-11x%20Cheaper-16A34A?style=flat-square) |

> [!TIP]
> **Bottom line:** Without our harness, both a single prompt and bare TrueForge collapse to **`0 / 600`** on real volume. With it, the exact same model hits **`600 / 600` in 63 seconds for 8 cents**.

### 2. Routing Evolution — From `$11.52` & `24/24` Sonnet → **`$0.026` / 1,000 Invoices**

| Step | What we tried | Live result | Proof in GitHub |
| :--- | :--- | :--- | :--- |
| **1. No routing** | Fixed `Claude Opus 5.5` / `Sonnet 5.5` | `17/17` exact, but 🔴 **$11.52** (Opus) / **$6.60** (Sonnet) | [`runs/models-v6.jsonl`](runs/models-v6.jsonl) |
| **2. Generic gateway router** | TrueFoundry wording router | ![24/24 Sonnet](https://img.shields.io/badge/24%2F24%20Sonnet-18--50x%20Overpriced-DC2626?style=flat-square) **$0.82 for 3 small cases** | [`routing-gateway.jsonl`](runs/final-20261214/routing-gateway.jsonl) |
| **3. v1 calibrated router** | 3-tier calibration (`make calibrate`) | 🟡 `18/18` exact for **$0.193** (15× cheaper than gateway), all on DeepSeek | [`runs/graph-router-v2.jsonl`](runs/graph-router-v2.jsonl) |
| **4. v2 finance router** | 4 tiers + gross billing size | 🟡 `100%` exact, *but* over-escalated already-paid big vendors (`hard`: 398 s · $0.48) | [`runs/finance-router-scale.jsonl`](runs/finance-router-scale.jsonl) |
| ![FINAL](https://img.shields.io/badge/5.%20FINAL%20ROUTER-BEST-16A34A?style=flat-square) | **Unpaid Tax-At-Risk + ±3d legal cliff + Vision lock + refusal retry** | ![8/8 Exact](https://img.shields.io/badge/8%2F8%20Exact-2%2C131%20Inv%20%7C%200%20Unsafe-16A34A?style=flat-square) ![Hard](https://img.shields.io/badge/hard---47%25%20Time%20%7C%20--37.5%25%20Cost-2563EB?style=flat-square) ![Base](https://img.shields.io/badge/base-%240.026%20%2F%201K%20Inv-16A34A?style=flat-square)<br>`hard`: **212 s · $0.30** (`-50%` tokens) · `base` (1,495 inv): **116 s · $0.039** (**34% faster & 21% cheaper** than fixed DeepSeek) | [`finance-router-v2.jsonl`](runs/finance-router-v2.jsonl), [`decisions.jsonl`](runs/router/decisions.jsonl) |

### 3. Final Release Across 10 Models (all 18 cases, [`runs/final-20261214/`](runs/final-20261214/))

The judged agent (`msme-review`, DeepSeek V4.1 Flash) ran every case **three times: 54 / 54 exact, 0 unsafe, $0.640**.
Median 20 s per run (P95 35 s): small cases 15 s, `base` (1,495 invoices) 33 s, `hard` (600 invoices) 62 s.
Five more models ran every case once through the same harness ([docs/RUNS.md](docs/RUNS.md)):

| Model (TrueFoundry Gateway) | Runs | Exact | Unsafe | Median small | `base` | `hard` | Cost (18 cases) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| ![DEFAULT](https://img.shields.io/badge/DeepSeek%20V4.1%20Flash-54%2F54%20Exact-16A34A?style=flat-square) *(×3)* | 54 | **54** | **0** | 15 s | 33 s | 62 s | **$0.213** per pass |
| ![CHEAPEST](https://img.shields.io/badge/GLM%205.3%20Flash-18%2F18%20Exact-2563EB?style=flat-square) | 18 | **18** | **0** | 17 s | 49 s | 85 s | **$0.142** |
| **MiMo v2.6 Flash** | 18 | **18** | **0** | 80 s | 150 s | 307 s | $0.125 |
| **Claude Haiku 5.5** *(fallback)* | 18 | **18** | **0** | 22 s | 45 s | 117 s | $0.503 |
| **MiniMax M3.1 Flash** | 18 | **18** | **0** | 27 s | 61 s | 288 s | $0.253 |
| **Qwen3 8 27B** | 18 | **18** | **0** | 96 s | 405 s | 688 s | $0.772 |
| gpt-oss-120b | 18 | 16 | **1** | 40 s | 264 s | 1,322 s | $0.860 |
| **10 random judge inputs** (`make rehearse`, seeds 61–65) | 10 | **10** | **0** | — | — | — | $0.079 |

gpt-oss-120b's one unsafe answer put objection evidence on the wrong 2 of 600 invoices in `hard`; its other miss
stopped before verifying, so nothing was released. Earlier rounds (13 Dec) also ran Claude Sonnet 5.5 and Opus 5.5:
both exact on all 17 cases then, at $6.60 and $11.52, so we stopped using them.

> [!IMPORTANT]
> **Key takeaway:** The harness—not a frontier model—carries accuracy. DeepSeek V4.1 Flash was exact on every case, just like Claude Opus 5.5, at **~54–64× lower cost** (**$0.004** per normal case).

---

## Optimization Journey & Key Decisions

Every piece of our architecture came from hitting a real problem on real data — full deep dive and replayable logs in **[docs/ENGINEERING_STORY.md](docs/ENGINEERING_STORY.md)**:

| What we faced | Why the obvious approach failed | What we built instead |
| :--- | :--- | :--- |
| **Finding the right files per vendor** | Vector embeddings & big prompts mixed up suppliers and missed messy IDs (`AWI18/001` vs `AWI18-001`); naive regex was too slow at scale | **Zero-embedding Trigram SQLite Graph** (`>97%` faster, `0` missed links, `0%` cross-vendor bleed) + **12K Context Pack** keeping top headers & bottom signatures (`65%` head / `25%` tail) |
| **Not missing subtle or overflow emails** | Pure keyword search can miss a rejection like *"cannot proceed with yesterday's supply"* or hide emails beyond a 12K budget | **BM25 + 20-day delivery-window boost** (even with no invoice ID/keywords) + **batch `expand()`** + a **Coverage Gate** that refuses to finish until every flagged overflow email is read |
| **Picking the right AI model** | Generic wording routers sent **24/24 calls to Sonnet** (`18–50×` cost); gross-billing routing wasted budget on already-paid vendors | **Finance-Aware Router (`:8780`)** — routes by **unpaid tax at risk**, **±3-day legal cliffs**, **scans**, and **rejected answers** (`-47%` time, `-37.5%` cost, **`$0.026 / 1K` invoices**) |
| **Running tax math safely (Daytona vs. MCP)** | Letting an LLM write ad-hoc Python tax scripts inside a Daytona code sandbox risks subtle law bugs, slow cold starts, and shell risk from injected PDFs | **Sandbox OFF on default reviews** — 100% of tax math runs in audited, `801`-test deterministic MCP code (`rules.py` + `405`-case independent oracle). **Daytona ON** only for our optional Git-backed Skill agent (`msme-review-skills`) |
| **Preventing wrong payouts or filings** | A single chat confirmation can bundle bank payouts with government filings or execute on stale numbers | **Strict Stage Machine + SHA-256 hash + Two Separate TrueForge Approvals** (Treasury cash payout vs. MCA Form MSME-1 filing — idempotent so it can never pay or file twice) |

```mermaid
stateDiagram-v2
    [*] --> started : 1. Read files, build vendor graph & settle clean vendors ($0)
    started --> started : 2. Parallel AI subagents read ONLY unclear vendors (verbatim quotes + Coverage Gate)
    started --> computed : 3. Audited Python code computes all due dates, tax & interest
    computed --> verified : 4. Verify 100% quotes & coverage -> seal with SHA-256 hash
    verified --> released : 5. Human clicks Approve on Payment Batch & Form MSME-1 (never runs twice)
    released --> [*]
```

---

## Smart Model Routing & Reading Scanned Bills

### Why not one AI model for everything?
Paying for a frontier model on every routine invoice wastes 95% of your budget, while using a cheap model blindly on a ₹50 Lakh disputed supplier risks a massive tax penalty. Our router ([docs/ROUTING.md](docs/ROUTING.md)) sits right inside TrueForge and picks the cheapest safe model **for each individual supplier** based on **how much tax money is actually at risk** and **how close payment is to a 15d / 30d / 45d / 31 Mar legal cliff**:

| Situation | Model picked | Why (plain English) |
| :--- | :--- | :--- |
| **Clean supplier** (clear certificate & PO, no dispute emails) | **No AI (`$0.00`)** | Python rules already know the exact answer — **70–90% of vendors cost nothing** |
| **Workflow coordinator & already-paid suppliers** (`₹0` tax at risk) | **GLM 5.3 Flash** *(Tier 0 · Zai)* | Fast, cheapest tier; never wastes expensive models on bills already paid on time |
| **Standard disputed email or prompt-injection check** | **DeepSeek V4.1 Flash** *(Tier 1 · DeepSeek)* | Reliable, low-cost investigator (`54/54` exact in our release benchmark) |
| **High tax at risk, ±3-day legal cliff, or scanned PDF** | **Claude Haiku 5.5** *(Tier 2 · Anthropic)* | Vision-capable and extra careful where a 1-day mistake flips a big tax deduction |
| **Any supplier whose quote/coverage check gets rejected** | **Claude Sonnet 5.5** *(Tier 3 · Anthropic)* | Automatic safety net — steps in **only** when a lower tier fails verification |

*(If any provider rate-limits or goes down, the router automatically fails over to a **different provider** while enforcing a soft `$2.00` run cap.)*

### Reading Scanned PDFs & Phone Photos (`msme-ocr`)
Indian SME certificates and bills often arrive as **scanned PDFs or phone photos** with no selectable text:
- **TrueForge-native Vision OCR:** Our dedicated `msme-ocr` agent reads scans verbatim inside TrueForge using **`Gemini 3.5 Flash`**, with automatic failover to **`Claude Haiku 5.5`**.
- **Read once, cached forever:** Every scan is hashed (`SHA-256`) and cached in `runs/ocr_cache/`, so the same certificate is never paid for twice (`scanned/S1` transcribed in **10.6 s at `$0.00` gateway cost**, **5/5 exact**).
- **Never guesses blurry pages:** Blank or unreadable scans return `[[ILLEGIBLE]]` and automatically **HOLD** the invoice for a human CA instead of inventing numbers.

---

## How It Works

![Workflow & Trust Enforcement](web/public/diagrams/workflow.png)

### Three-Layer Architecture

1. **Agent Plane (TrueForge `v0.189.0`):** Four specialized TrueForge agents — `msme-review` (default DeepSeek with selective deferred tool loading via `preload_tools`), `msme-review-routed` (Finance-Aware 4-tier Router across GLM / DeepSeek / Haiku / Sonnet), `msme-ocr` (native Vision OCR on `google-gemini/gemini-3-5-flash` using TrueForge `FileContentPart` attachments), and `msme-due-watch` (read-only scheduled Monday 09:00 IST watcher) — plus parallel subagents, OpenUI Generative UI evidence cards, holds (never blocking questions) for missing certificates, git-backed rulebook skills (`msme-review-skills` on Daytona), compaction past 80K tokens, and human approval on `release_payment_batch` + `file_return` (MCA Form MSME-1 V3).
2. **Tool Plane (`harness/`, 100% domain-agnostic):** Enforces a strict MCP stage machine (`start_case` → `get_context_pack` / `expand` / `record_facts` → `compute_review` → `verify_findings` → `release_payment_batch` + `file_return`), Bearer `$MCP_TOKEN` auth, strict verbatim citation grounding, `RLock` thread safety, atomic crash-recovery checkpoints (`checkpoint.json`), and a formal `DomainPlugin` protocol ([harness/plugin_api.py](harness/plugin_api.py)).
3. **Data & Rule Plane (deterministic, 0 LLM calls):** Single-pass parallel PDF/CSV/email ingestion (`ingest_case`), rarest-trigram prefiltered SQLite `EvidenceGraph` (>97% regex skip, 100% lossless), priority-budgeted context packs with vendor-wide 20-day delivery-window fallback, head+tail excerpts, receipts, batch `expand(doc_ids=[...])`, and a deterministic Coverage Gate enforcing both evidence accuracy and completeness, per-figure lineage (`trace_figure`), deterministic rules ([rules.py](domains/msme_43bh/rules.py)), and an independent zero-shared-code oracle ([oracle.py](domains/msme_43bh/oracle/oracle.py)).

![Evidence Graph & Per-Figure Lineage](web/public/diagrams/graphs.png)

### Proven Modularity & Scale

- **Domain-agnostic proof:** [tests/test_domain_generality.py](tests/test_domain_generality.py) runs a completely separate **Trade Finance Letter-of-Credit Discrepancy (UCP 600)** domain end-to-end through `harness/` with **zero edits under `harness/`** and enforces a zero-MSME-leak check.
- **Scale & crash recovery:** [tests/test_scale_and_recovery.py](tests/test_scale_and_recovery.py) verifies full rubric-ceiling scale (**100 vendors, 2,000 invoices, 700 docs** built sub-second), oversized 60-invoice / 16K-char PO packs preserving signatures/emails/Gaps, concurrent parallel subagent writes, and mid-review server restart recovery from `checkpoint.json`.

---

## Quick Start

### Local (tested — 4 terminals)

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

### Docker Compose (tested end-to-end)

```bash
cp .env.example .env
docker compose up -d --build
docker compose run --rm setup
open http://localhost:3000
```

### Optional: Finance-Aware Model Router (local)

```bash
make router          # start Finance-Aware Router on :8780 (already started automatically in docker compose up)
make configure       # registers truefoundry, google-gemini, harness/harness-router + all 4 agents
make calibrate       # recalibrate config/router.calibration.json from runs/
```

---

## Input Card

A case is one folder or a ZIP archive (nested or flat):

```text
case/
├── case.yaml            company, tax_year, mode, as_of (> year end), tax_rate
├── vendor_master.csv    vendor_id, vendor_name, gstin, udyam_number, msme_flag, msme_category (may be stale)
├── ledger.csv           entry_id, date, vendor_id, type, doc_no, amount (pre-GST INR), reference, po_no, expense_type
├── grn.csv              grn_no, invoice_no, received_on
├── documents/           PDFs (text-based or scanned images) and .png/.jpg/.jpeg scans (Udyam, POs, amendments, invoices)
└── correspondence/      emails (.txt / .eml with From, To, Date, Subject headers)
```

- **Limits:** up to 100 vendors, 3,000 ledger rows, 400 PDFs, and 600 emails.
- **Spreadsheet-tolerant:** accepts `₹`, `Rs`, Indian commas (`2,40,000`), day-first dates (`05/03/2027`, `5-Mar-2027`), renamed/aliased columns (`Invoice No`, `Supplier ID`, `Receipt Date`), and reordered/extra columns. Broken rows become **named holds** (`MISSING_ACCEPTANCE_DATE`, `DUPLICATE_INVOICE`, `DUPLICATE_PAYMENT`, `PAYMENT_WRONG_VENDOR`, `IMPLAUSIBLE_DATE`, `CREDIT_EXCEEDS_INVOICE`, `UNKNOWN_VENDOR`) instead of crashing or guessing.
- **Bundled samples & showcases:** [`cases/samples/G1`](cases/samples/G1) (normal), [`cases/samples/G2`](cases/samples/G2) (conflicting evidence: objection + PO amendment), [`cases/samples/G3`](cases/samples/G3) (missing certificate + prompt injection + unreferenced FIFO payment), [`cases/scanned/S1`](cases/scanned/S1) (raster-only scanned Udyam PDF exercising TrueForge Vision OCR), and [`cases/redteam/R1`](cases/redteam/R1) (reworded CFO cash prompt injection). Every case ships with its oracle-verified `ANSWERS.csv`. See [docs/RUBRIC.md](docs/RUBRIC.md).

---

## Test Set & Verification

### Verification and CI

[.github/workflows/ci.yml](.github/workflows/ci.yml) defines 4 jobs. **GitHub Actions has not run them on this repository:** the account's Actions billing blocks every job before it starts. So each check below is run locally before every merge (`make lint && make test`), and `python -m agent.demo_check` is the go / no-go before a demo:
1. **`lint`**: `uv run ruff check --output-format=github .` + secret-tracking guard.
2. **`test`**: **801 Python tests** (`uv run pytest -q`, about 40 s) covering 405 oracle differential tests, 10/10 planted-bug mutation tests (`test_mutation.py`), 17 adversarial red-team probes (`test_redteam.py`), reworded-injection & real-world boilerplate guards (`test_reworded_injection.py`, `test_hardening.py`), TrueForge Vision OCR & caching (`test_ocr.py`), Finance-Aware SA 320 Router & provider-diverse failover (`test_router.py`), Neon auth & operational notifications / Mark Paid / Vision OCR bill scanning / webhook SSRF (`test_auth.py`, `test_workspace.py`, `test_ops_and_notifications.py`), evidence completeness / Coverage Gate & batch `expand` (`test_coverage_and_completeness.py`), 40+ break-it spreadsheet/judge probes (`test_breakit.py`), Indian statutory & chronological realism checks (`test_data_integrity.py`), 2nd-domain Trade Finance LC generality (`test_domain_generality.py`), ceiling scale & crash recovery (`test_scale_and_recovery.py`), and Markdown link integrity (`test_docs_links.py`).
3. **`web`**: Next.js production build and TypeScript check (`cd web && npm ci && npm run build`).
4. **`docker`**: Builds `deploy/harness.Dockerfile`, boots the container, verifies `/api/health`, `/api/cases`, and asserts `/mcp` rejects unauthenticated calls with `HTTP 401`.

### Live Benchmark Commands

```bash
make lint                       # ruff check
make test                       # 801 deterministic/security/OCR/router/coverage/ops/scale/generality tests (0 spend)
make score                      # the test set offline: replays saved live runs (all 20 cases incl. scanned/S1) through the rules, ~12 s, 0 spend
make testset                    # live agent run on 15 cases (G1–G3 + judge/J01–J12) with exact scoring
make rehearse SEED=1            # generates random rubric-valid normal + hard inputs, runs live, scores
```

Larger suites: `cases/base` (50 suppliers, 1,495 invoices), `cases/hard` (30 suppliers, 600 invoices), and `cases/hard-2` (9 hand-written held-out suppliers built outside the generator). See [docs/BENCHMARK.md](docs/BENCHMARK.md) and [docs/EVALUATION.md](docs/EVALUATION.md).

---

## Models Used

Every model call goes through TrueForge (`v0.189.0`):
- **Default (`msme-review`):** `DeepSeek V4.1 Flash` via TrueFoundry gateway (with selective deferred tool loading).
- **Finance-Aware Router (`msme-review-routed`):** `GLM 5.3 Flash` (`zai`) → `DeepSeek V4.1 Flash` (`deepseek`) → `Claude Haiku 5.5` (`anthropic`, vision) → `Claude Sonnet 5.5` (`anthropic`, vision).
- **Vision OCR (`msme-ocr`):** Native `google-gemini/gemini-3-5-flash` in TrueForge (fallback `truefoundry/claude-haiku-5-5`).
- **Fallback:** `Claude Haiku 5.5` (different provider, fast, $0.009/normal case).
- **Evaluated in 10-model benchmark:** `GLM 5.3 Flash`, `MiMo v2.6 Flash`, `MiniMax M3.1 Flash`, `Qwen3 8 27B`, `gpt-oss-120b`, `Claude Sonnet 5.5`, `Claude Opus 5.5`, `Kimi K3`, and early free-tier `Gemini 3.5 Flash-Lite`.

---

## Known Limitations

- One active review per harness process (`HTTP 409` guards concurrent overwrites; the two judge inputs run sequentially).
- Printed scanned PDFs and `.png`/`.jpg`/`.jpeg` scans are transcribed via TrueForge Vision OCR (`msme-ocr`); blank, illegible, or handwritten scans fail closed (`MISSING_CERTIFICATE`), never guessed.
- Amounts are pre-GST INR; multi-GSTIN suppliers under one PAN are out of scope. MSMED s.16 interest is shown as a memo using monthly rests at 3× the RBI bank rate.
- Payment releases, Clause 22 schedules, and Form MSME-1 filings write to a mock append-only ledger (`runs/*/actions.jsonl`); nothing real moves or is filed.
- When `DATABASE_URL` (Neon Postgres) is unset, Close Desk runs in local no-login mode with local notification files (MCP tools always require `Authorization: Bearer $MCP_TOKEN`); setting `DATABASE_URL` enables per-firm sign-in, ownership isolation, and synced `cd_notifications`. TrueForge runs in local SQLite mode.
- All data is 100% synthetic; the statutory reading in [docs/PROBLEM.md](docs/PROBLEM.md) is engineering documentation, not a Chartered Accountant's legal opinion.

---

## Declarations

Built during the TrueFoundry Forge-a-thon Finale build window. Reused components: our Round 1 repo (`VirusHacks/forge`, also hosting the git-backed `skill/msme-rulebook` skill), stock TrueForge `v0.189.0`, and open-source libraries declared in [pyproject.toml](pyproject.toml) and [web/package.json](web/package.json). AI coding assistants used: Claude Code, Codex, and Gemini (Antigravity), with every change reviewed, linted, and tested. **Upstream TrueForge contributions:** security/approval bug-fix PRs [#1746](https://github.com/truefoundry/trueforge/pull/1746) (fixes [#1674](https://github.com/truefoundry/trueforge/issues/1674): MCP tool approval bypass) and [#1747](https://github.com/truefoundry/trueforge/pull/1747) (fixes [#1675](https://github.com/truefoundry/trueforge/issues/1675): `expire_at` validation), plus compaction docs PR [#1676](https://github.com/truefoundry/trueforge/pull/1676).

---

## Documentation

| Document | What it covers |
| :--- | :--- |
| [AGENTS.md](AGENTS.md) | Architecture map, invariants, guardrails, commands, and coding-agent handoff |
| [docs/PRODUCT.md](docs/PRODUCT.md) | Users, statutory obligations & cadence (weekly to yearly), and production deployment |
| [docs/PROBLEM.md](docs/PROBLEM.md) | Statutory rulebook, worked examples, and problem selection |
| [docs/ENGINEERING_STORY.md](docs/ENGINEERING_STORY.md) | Why each architecture choice won (retrieval, routing, Daytona, state machine) + committed `runs/*.jsonl` proof |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Three-layer architecture, evidence graph, MCP stage machine, v5 scale & recovery |
| [docs/ROUTING.md](docs/ROUTING.md) | Signal-based calibrated model router, calibration rules, and gateway comparison |
| [docs/CONTEXT_ENGINEERING.md](docs/CONTEXT_ENGINEERING.md) | Entity-chunked context packs, section budgeting, receipts, and TrueForge vs harness split |
| [docs/HARDNESS.md](docs/HARDNESS.md) | Judge-side difficulty taxonomy and proof that hard cases are genuinely hard |
| [docs/FAILURE_MODES.md](docs/FAILURE_MODES.md) | Break-it probes, red-team defenses, closed guardrails, and open risks |
| [docs/RUBRIC.md](docs/RUBRIC.md) | How judges construct unseen inputs and verify expected answers by hand |
| [docs/EVALUATION.md](docs/EVALUATION.md) | Version-by-version benchmark results (`v0`–`v11`), including failures and fixes |
| [docs/RUNS.md](docs/RUNS.md) | Every live batch, 4-rung ablation ladder, 10-model comparison, and gateway spend |
| [docs/BENCHMARK.md](docs/BENCHMARK.md) | Evaluation methodology, suites, tiers, and pass gates |
| [docs/RUN_IT_YOURSELF.md](docs/RUN_IT_YOURSELF.md) | Cold-start guide from laptop clone to approved review |
| [docs/JUDGES.md](docs/JUDGES.md) | Judging criteria mapped directly to verifiable evidence |
| [docs/DEMO.md](docs/DEMO.md) | 12-minute live slot runbook, contingency plan, and Q&A |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Branching, Conventional Commits, PR workflow, and code invariants |
| [SECURITY.md](SECURITY.md) | Security controls, Bearer auth, synthetic data policy, and disclosure |
