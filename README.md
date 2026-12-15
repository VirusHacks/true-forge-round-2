# MSME Close Desk

![MSME Close Desk — System Architecture](web/public/diagrams/architecture.png)

> **An evidence-grounded MSME supplier-liability investigator built on [TrueForge](https://github.com/truefoundry/trueforge) (`v0.189.0`) and a domain-agnostic financial harness.**
> Rebuilds every statutory due date from source PDFs and emails, computes exact year-end disallowance under **Income-tax Act 2025 s.37(2)(g)** (formerly **s.43B(h)**) and **MSMED Act s.15/16**, traces every rupee to its source, and gates both the **Clause 22 / payment batch** and **Form MSME-1** behind human approval in TrueForge.

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![TrueForge 0.189.0](https://img.shields.io/badge/TrueForge-0.189.0-6366F1)](https://github.com/truefoundry/trueforge)
[![Tests: 799 passing locally](https://img.shields.io/badge/Tests-799%20passing%20locally-16A34A)](#verification-and-ci)
[![Final release: 54/54 exact](https://img.shields.io/badge/Final%20release-54%2F54%20exact%20%7C%200%20unsafe-0EA5E9)](docs/RUNS.md)
[![Synthetic Data Only](https://img.shields.io/badge/Data-100%25%20Synthetic-F59E0B)](SECURITY.md)

[Quick Links](#quick-links) · [The Problem](#the-problem-and-who-uses-it) · [Measured Results](#measured-results) · [Architecture](#how-it-works) · [Model Routing](#signal-based-model-routing) · [Quick Start](#quick-start) · [Input Card](#input-card) · [Test Set](#test-set) · [Limitations](#known-limitations) · [Docs](#documentation)

---

## Quick Links

| Artifact | Location | What's inside |
| :--- | :--- | :--- |
| Judges' Evidence Map | [docs/JUDGES.md](docs/JUDGES.md) | Criterion-by-criterion proof mapped to files, tests, and live sessions |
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

**Design thesis:** *The LLM investigates documents and records verbatim-grounded facts; deterministic Python rules compute every rupee and due date; TrueForge enforces human approval before releasing the payment batch / Clause 22 schedule and filing Form MSME-1.*

---

## Measured Results

Every number below is re-scored from saved `result.json` files via `python -m harness.eval.report` against an **independent zero-shared-code oracle** ([docs/RUNS.md](docs/RUNS.md), [docs/EVALUATION.md](docs/EVALUATION.md)).

### 1. Four-Rung Ablation Ladder (same model: `DeepSeek V4.1 Flash`)

| Case | Rung 1: No AI (regex + rules) | Rung 2: Pure AI (1 prompt) | Rung 3: TrueForge only | **Rung 4: Full Harness** | Cost (Rung 4) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `samples/G2` (4 inv) | 3/4 (1 unsafe) | 4/4 (0% cited) | 4/4 (0% cited) | **4/4** (`3/3` runs, **100% cited**) | $0.007 |
| `hard-2` (held-out, 12 inv) | 7/12 (3 unsafe) | 10/12 (**2 silent errors**) | 12/12 (0% cited) | **12/12** (`3/3` runs, **100% cited**) | $0.021 |
| `hard` (30 vendors, 600 inv) | 100/600 (2 unsafe) | **0/600** | **0/600** (error after 993 s, $0.86) | **600/600** (`3/3` runs, **100% cited**, 63 s) | $0.077 |

### 2. Final release (14–15 Dec, final code; all 18 cases: `G1–G3`, `J01–J12`, `base`, `hard`, `hard-2`)

The judged agent (`msme-review`, DeepSeek V4.1 Flash) ran every case **three times: 54 / 54 exact, 0 unsafe, $0.640**.
Median 20 s per run (P95 35 s): small cases 15 s, `base` (1,495 invoices) 33 s, `hard` (600 invoices) 62 s.
Five more models ran every case once through the same harness ([docs/RUNS.md](docs/RUNS.md)):

| Model (TrueFoundry Gateway) | Runs | Exact | Unsafe | Median small | `base` | `hard` | Cost (18 cases) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **DeepSeek V4.1 Flash** *(default, ×3)* | 54 | **54** | **0** | 15 s | 33 s | 62 s | **$0.213** per pass |
| **GLM 5.3 Flash** | 18 | **18** | **0** | 17 s | 49 s | 85 s | **$0.142** |
| **MiMo v2.6 Flash** | 18 | **18** | **0** | 80 s | 150 s | 307 s | $0.125 |
| **Claude Haiku 5.5** *(fallback)* | 18 | **18** | **0** | 22 s | 45 s | 117 s | $0.503 |
| **MiniMax M3.1 Flash** | 18 | **18** | **0** | 27 s | 61 s | 288 s | $0.253 |
| **Qwen3 8 27B** | 18 | **18** | **0** | 96 s | 405 s | 688 s | $0.772 |
| gpt-oss-120b | 18 | 16 | **1** | 40 s | 264 s | 1,322 s | $0.860 |
| **10 random judge inputs** (`make rehearse`, seeds 61–65) | 10 | **10** | **0** | — | — | — | $0.079 |

gpt-oss-120b's one unsafe answer put objection evidence on the wrong 2 of 600 invoices in `hard`; its other miss
stopped before verifying, so nothing was released. Earlier rounds (13 Dec) also ran Claude Sonnet 5.5 and Opus 5.5:
both exact on all 17 cases then, at $6.60 and $11.52, so we stopped using them.

> **Key takeaway:** The harness—not a frontier model—carries accuracy. DeepSeek V4.1 Flash was exact on every case, as Claude Opus 5.5 was in the earlier round, at **about 54× lower cost** (**$0.004** per normal case).

---

## How It Works

![Workflow & Trust Enforcement](web/public/diagrams/workflow.png)

### Three-Layer Architecture

1. **Agent Plane (TrueForge `v0.189.0`):** Four specialized TrueForge agents — `msme-review` (default DeepSeek with selective deferred tool loading via `preload_tools`), `msme-review-routed` (Finance-Aware 4-tier Router across GLM / DeepSeek / Haiku / Sonnet), `msme-ocr` (native Vision OCR on `google-gemini/gemini-3-5-flash` using TrueForge `FileContentPart` attachments), and `msme-due-watch` (read-only scheduled Monday 09:00 IST watcher) — plus parallel subagents, OpenUI Generative UI evidence cards, holds (never blocking questions) for missing certificates, git-backed rulebook skills (`msme-review-skills` on Daytona), compaction past 80K tokens, and human approval on `release_payment_batch` + `file_return` (MCA Form MSME-1 V3).
2. **Tool Plane (`harness/`, 100% domain-agnostic):** Enforces a strict MCP stage machine (`start_case` → `get_context_pack` / `expand` / `record_facts` → `compute_review` → `verify_findings` → `release_payment_batch` + `file_return`), Bearer `$MCP_TOKEN` auth, strict verbatim citation grounding, `RLock` thread safety, atomic crash-recovery checkpoints (`checkpoint.json`), and a formal `DomainPlugin` protocol ([harness/plugin_api.py](harness/plugin_api.py)).
3. **Data & Rule Plane (deterministic, 0 LLM calls):** Single-pass parallel PDF/CSV/email ingestion (`ingest_case`), rarest-trigram prefiltered SQLite `EvidenceGraph` (>97% regex skip, 100% lossless), priority-budgeted context packs with head+tail excerpts and receipts, per-figure lineage (`trace_figure`), deterministic rules ([rules.py](domains/msme_43bh/rules.py)), and an independent zero-shared-code oracle ([oracle.py](domains/msme_43bh/oracle/oracle.py)).

![Evidence Graph & Per-Figure Lineage](web/public/diagrams/graphs.png)

### Proven Modularity & Scale

- **Domain-agnostic proof:** [tests/test_domain_generality.py](tests/test_domain_generality.py) runs a completely separate **Trade Finance Letter-of-Credit Discrepancy (UCP 600)** domain end-to-end through `harness/` with **zero edits under `harness/`** and enforces a zero-MSME-leak check.
- **Scale & crash recovery:** [tests/test_scale_and_recovery.py](tests/test_scale_and_recovery.py) verifies full rubric-ceiling scale (**100 vendors, 2,000 invoices, 700 docs** built sub-second), oversized 60-invoice / 16K-char PO packs preserving signatures/emails/Gaps, concurrent parallel subagent writes, and mid-review server restart recovery from `checkpoint.json`.

---

## Finance-Aware Model Routing & Vision OCR

Standalone TrueForge `0.189.0` reports auto model routing as `not_supported`, and TrueFoundry's wording-based gateway router sent `24/24` agent calls to Sonnet (`18–50×` cost). We built a transparent OpenAI-compatible relay ([harness/router/](harness/router/), documented in [docs/ROUTING.md](docs/ROUTING.md), included in `docker-compose.yml` and selectable directly in Close Desk as `msme-review-routed`):

- **4-tier, 3-provider ladder** (`config/router.yaml`): `glm-5-3-flash` (`zai`) → `deepseek-v4-1-flash` (`deepseek`) → `claude-haiku-5-5` (`anthropic`, vision) → `claude-sonnet-5-5` (`anthropic`, vision).
- **Finance-specific signals:** Tax-at-risk SA 320 materiality (`plugin_entity_exposure`: evaluates year-end unpaid revenue rupees, `tax_at_risk`, and `at_risk_share` — suppressing materiality escalation when ₹0 tax is at risk), **statutory deadline boundary proximity** (±3 days of 15d/30d/45d/31 Mar cliffs), **asymmetric Section 270A flip-risk tagging**, financial risk class (`routine`, `legal_judgment`, `adversarial`, `ocr_vision`), noisy-OR flag difficulty + calibration (`make calibrate`), vision modality lock, closed-loop MCP `isError` refusal escalation, soft run budget cap (`$2.00`), and provider-diverse `429/5xx` failover.
- **TrueForge-native Vision OCR (`harness/ingest/ocr.py`):** Scanned image-only PDFs and `.png`/`.jpg`/`.jpeg` uploads are transcribed through TrueForge's `msme-ocr` agent (`google-gemini/gemini-3-5-flash`, fallback `truefoundry/claude-haiku-5-5`) with SHA-256 disk caching (`runs/ocr_cache/`), `[[ILLEGIBLE]]` fail-closed safety, and `SCANNED_DOCUMENT` routing escalation. **Every model call — including OCR and routing — goes through TrueForge.**
- **Measured live result (15 Dec, 8 cases / 2,131 invoices: `G1–G3`, `scanned/S1`, `redteam/R1`, `hard-2`, `base`, `hard`):** **8 / 8 exact, 0 unsafe, 8 / 8 approvals**, dynamically exercising all 4 tiers across 3 providers (63 GLM, 66 DeepSeek, 78 Haiku, 5 Sonnet calls on `base`+`hard`; 16 zero-at-risk calls saved, 48 statutory boundary calls protected). The 1,495-invoice `base` case completed in **116 s for $0.039 ($0.026 / 1,000 invoices)** (34% faster & 21% cheaper than fixed DeepSeek), `hard` dropped **47% in time and 37.5% in cost ($0.48 → $0.30)** via Tax-At-Risk materiality, and `scanned/S1` transcribed its raster-only Udyam scan in **10.6 s ($0.00 gateway credit)** at **100% exact**. Every decision is logged in `runs/router/decisions.jsonl` and shown in the Close Desk audit pack.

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
2. **`test`**: **799 Python tests** (`uv run pytest -q`, about 40 s) covering 405 oracle differential tests, 10/10 planted-bug mutation tests (`test_mutation.py`), 17 adversarial red-team probes (`test_redteam.py`), reworded-injection & real-world boilerplate guards (`test_reworded_injection.py`, `test_hardening.py`), TrueForge Vision OCR & caching (`test_ocr.py`), Finance-Aware SA 320 Router & provider-diverse failover (`test_router.py`), Neon auth & operational notifications / Mark Paid / Vision OCR bill scanning / webhook SSRF (`test_auth.py`, `test_workspace.py`, `test_ops_and_notifications.py`), 40+ break-it spreadsheet/judge probes (`test_breakit.py`), Indian statutory & chronological realism checks (`test_data_integrity.py`), 2nd-domain Trade Finance LC generality (`test_domain_generality.py`), ceiling scale & crash recovery (`test_scale_and_recovery.py`), and Markdown link integrity (`test_docs_links.py`).
3. **`web`**: Next.js production build and TypeScript check (`cd web && npm ci && npm run build`).
4. **`docker`**: Builds `deploy/harness.Dockerfile`, boots the container, verifies `/api/health`, `/api/cases`, and asserts `/mcp` rejects unauthenticated calls with `HTTP 401`.

### Live Benchmark Commands

```bash
make lint                       # ruff check
make test                       # 799 deterministic/security/OCR/router/ops/scale/generality tests (0 spend)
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

*All data in this repository is 100% synthetic.*
