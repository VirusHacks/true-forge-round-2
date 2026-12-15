# Architecture

> Overview of how **MSME Close Desk** is built: the three-layer runtime, the evidence and lineage graphs,
> the MCP workflow state machine, domain-pack modularity, and scale/resilience engineering.
> Related: [PROBLEM.md](PROBLEM.md) · [PRODUCT.md](PRODUCT.md) · [CONTEXT_ENGINEERING.md](CONTEXT_ENGINEERING.md) · [ROUTING.md](ROUTING.md)

---

## 1. System Design in One Paragraph

**TrueForge** runs the agent loop, parallel subagents, Generative UI, and human approval gates; **our Python MCP
harness** owns ingestion, the evidence graph, budgeted context packs, grounding guards, and deterministic rules.
When a case folder is loaded, deterministic code validates every table, extracts PDF/email text in one pass, and
builds a SQLite **evidence graph** linking documents to suppliers and invoices. Only suppliers requiring human-like
judgement (buried objections, prose certificates, email amendments, conflicts, or injections) are sent to isolated
TrueForge subagents. Each subagent reads one budgeted context pack and submits structured, verbatim-cited facts.
Deterministic rules compute every rupee, due date, interest memo, and Form MSME-1 return; a canonical SHA-256
**findings hash** binds the verified results to two human-approved actions in TrueForge (`release_payment_batch` and
`file_return`).

---

## 2. Three-Layer Runtime

```text
┌──────────────────────────── AGENT PLANE (TrueForge v0.189.0) ───────────────────────────┐
│ 4 agents: msme-review (deferred tools) · msme-review-routed · msme-ocr · msme-due-watch │
│ Parallel subagents (one per flagged supplier) · holds (never blocking questions)        │
│ Native Vision OCR (FileContentPart) · Generative UI · named-tool approval (2 actions)   │
│ Git-backed rulebook skill (Daytona sandbox) · paused weekly read-only watch schedule    │
└──────────────────────────────────────────┬──────────────────────────────────────────────┘
                                           │ MCP over HTTP (Authorization: Bearer $MCP_TOKEN)
┌──────────────────────────────────────────▼──────── TOOL PLANE (harness/ MCP + REST) ────┐
│ Enforced stage machine (refuses out-of-order calls) · RLock concurrency safety          │
│ Context packer + receipts · strict verbatim grounding · findings hash · trace_figure    │
│ Atomic checkpoints (checkpoint.json) · Finance-Aware 4-Tier Router (SA 320 + failover)  │
└──────────────────────────────────────────┬──────────────────────────────────────────────┘
                                           │ reads
┌──────────────────────────────────────────▼──────── DATA & RULE PLANE (0 LLM calls*) ────┐
│ Case folder: case.yaml, CSVs, PDFs (text or scanned -> msme-ocr + SHA-256 cache), mail  │
│ Single-pass parallel ingest → rarest-trigram SQLite evidence graph → rules + oracle     │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

**Why the workflow lives in the MCP server:** TrueForge decides *when* to invoke tools and handles streaming,
subagents, retries, and approvals; the MCP server enforces *what is legally allowed next* and *what counts as
grounded evidence*. That gives strict workflow discipline inside one transparent TrueForge session without
modifying TrueForge itself.

---

## 3. Evidence Graph & Per-Figure Lineage Graph

### Evidence Graph (`harness/graph/store.py`)
Built deterministically at ingest in SQLite (0 model calls):
- `docs(doc_id, kind, title, date)` — every PDF and email in the case.
- `links(doc_id, page, entity, record, via, value)` — an edge exists whenever an entity's identifier from
  `domain.yaml` (Udyam number, GSTIN, vendor name, PO number, or invoice number) appears in a document page.
  Invoice and PO numbers support loose separator matching (`AWI18/001`, `AWI18-001`, `AWI18 001`).
- **Provenance & bleed detection:** `link_reasons(entity, doc_id)` explains why any document was linked, and
  `shared_docs()` detects multi-entity PDFs and tags them `[SHARED with ...]` inside context packs.
- **Sub-linear scaling:** Every identifier is bucketed by its rarest alphanumeric 3-gram (or 2-gram for 2-char IDs)
  before running the exact boundary regex. This skips >95% of regex evaluations while remaining 100% mathematically
  lossless (verified against brute force in `tests/test_graph_engineering.py`).

### Per-Figure Lineage Graph (`trace_figure` + `/api/trace`)
Every computed invoice figure carries a structured derivation chain—`evidence → extracted fact → statutory rule →
computed rupee`—accessible both to the agent via `trace_figure(record_id)` and to users in the Close Desk UI
(*"How this was worked out"*).

---

## 4. Enforced MCP Workflow State Machine

All nine tools live in `harness/mcp/server.py`. Calling a tool out of stage order returns an explicit error naming
the required prerequisite tool.

| Stage | Tool | Kind | Purpose |
|---:|---|---|---|
| 1 | `start_case` | Deterministic (0 LLM) | Validates & ingests case in one pass, builds evidence graph, runs first pass, flags suppliers needing investigation |
| 2 | `get_context_pack(entity_id)` | Deterministic | Returns the entity's ≤ 12K-char budgeted pack, draft facts, flags, complete document list, fact schema, and evidence rules |
| 2 | `expand(doc_id, page, doc_ids)` | Deterministic | Returns full text of one document/page or a batch of up to 10 `doc_ids` (12K cap) when an excerpt is clipped or a flagged email was stubbed |
| 2 | `record_facts(entity_id, facts)` | Grounded validation | Typed schema (`FactsModel`). Refuses unread stubbed flagged docs (Coverage Gate), ungrounded quotes, cross-supplier documents/emails, invalid buyer-sender objections, dropped POs, or false quarantines (`isError`) |
| 3 | `compute_review` | Deterministic rules | Applies `domains/msme_43bh/rules.py` to all entities; lists any flagged entities still unrecorded |
| 4 | `verify_findings` | Independent checks | Verifies every flagged entity was recorded, every stubbed flagged doc was expanded (`coverage.complete`), and every citation is grounded; writes `result.json`, builds the Generative UI evidence card, and returns the canonical SHA-256 `findings_hash` |
| 4+ | `trace_figure(record_id)` | Read-only lineage | Returns the cited derivation chain (evidence → fact → rule → rupee) for any invoice |
| 5 | `release_payment_batch(findings_hash)` | **Approval-gated** | Commits the Clause 22 tax-audit schedule and unpaid late payment batch to the mock ledger; requires TrueForge human approval and matching hash; idempotent; closes review |
| 5 | `file_return(findings_hash)` | **Approval-gated** | Files the half-yearly Form MSME-1 draft return to the mock ledger; requires TrueForge human approval and matching hash; idempotent |

---

## 5. Models, Finance-Aware Routing & TrueForge Vision OCR

Every model call — including routing and Vision OCR — goes through TrueForge:
- **Default agent (`msme-review`):** `DeepSeek V4.1 Flash` with selective deferred tool loading (`preload_tools` keeps core + approval tools warm while deferring `expand` and `trace_figure`).
- **Finance-Aware 4-Tier Router (`msme-review-routed` via `harness/harness-router`):** Sits between TrueForge and the gateway (`docker-compose.yml` service `router`, selectable in Close Desk), routing across 3 providers (`glm-5-3-flash` → `deepseek-v4-1-flash` → `claude-haiku-5-5` → `claude-sonnet-5-5`) using SA 320 monetary materiality, financial risk class (`routine`, `legal_judgment`, `adversarial`, `ocr_vision`), vision modality, closed-loop MCP `isError` refusals, soft budget cap, and provider-diverse `429/5xx` failover. See [ROUTING.md](ROUTING.md).
- **Native Vision OCR (`msme-ocr` via `harness/ingest/ocr.py`):** Transcribes scanned image-only PDFs and `.png`/`.jpg`/`.jpeg` scans through TrueForge Sessions API (`FileContentPart`) on `google-gemini/gemini-3-5-flash` with automatic TrueForge failover to `truefoundry/claude-haiku-5-5`, SHA-256 disk caching (`runs/ocr_cache/`), 2048px normalization, and `[[ILLEGIBLE]]` fail-closed safety.
- **Fallback:** `Claude Haiku 5.5` (separate provider, switchable in one command via `make register MODEL=...`).

---

## 6. Web Application & Deployment

**MSME Close Desk** (`web/`) is a Next.js application backed by the harness REST API (`harness/app_api.py`, `harness/workspace/api.py`, `harness/auth.py`):
- **Pages & Self-Explanatory Guidance:** **Home**, **New review** (ZIP dropzone, visual ZIP guide, Finance Router selector, live 5-stage progress + TrueForge session drawer), **Results** (`Summary`, `Suppliers`, `Action list`, `Audit pack` with MCA Form MSME-1 V3 4-bucket bar, and `Agent trail` with Finance Router telemetry), **Clients** all-year workspaces (1-click **Mark Paid**, **Add / Scan Invoice** via TrueForge Vision OCR, **12-Month FY Tracker**, Read-Only Tally sync, Resend/SMTP + Slack/WhatsApp alerts), global **Alerts** bell drawer, and **How it works**. Built with 3rd-party UI primitives (`driver.js` spotlight walkthroughs, `@radix-ui/react-popover` + `@radix-ui/react-tooltip` `?` toggletips, `lucide-react` icons, `sonner` toasts).
- **Neon Postgres Auth & Operational State:** Setting `DATABASE_URL` enables per-firm sign-in (`cd_users`, `cd_sessions`, `cd_owners`) and synced escalation notifications (`cd_notifications`); omitting it runs seamlessly in local no-login mode with per-workspace local alert files.
- **Why uploads go to the backend, not chat attachments:** Sending 150 PDFs as chat attachments floods the model
  context. Uploads go to `POST /api/cases/upload` (validated with ZIP-bomb & path-traversal limits), and the chat
  session references only the active case.
- **Deployment:** Run locally with `make trueforge`, `make mcp`, `make router`, `make web-prod` (standalone Next.js),
  via `docker-compose.yml` (`trueforge`, `router`, `harness`, `watch`, `web`, and one-off `setup` container with
  healthchecks and `restart: unless-stopped`), or on AWS (`deploy/aws/`: S3/CloudFront static site + EC2 `t4g.micro`
  running `trueforge`, internal `router`, and `harness`). Inside Compose, `harness` and `router` stay on the internal
  network and `/mcp` enforces `Authorization: Bearer $MCP_TOKEN`.

---

## 7. Modularity: Domain-Agnostic Core vs Domain Packs

The `harness/` package contains **zero MSME-specific logic, tax laws, or field names**. All task-specific rules,
schemas, and document classifiers live in a domain pack implementing the typed `DomainPlugin` protocol
(`harness/plugin_api.py`).

```text
harness/                         ← 100% domain-agnostic financial investigation harness
├── plugin_api.py  formal DomainPlugin Protocol, domain.yaml & plugin contract validators
├── state.py       atomic checkpoint.json persistence (os.replace) & crash recovery
├── ingest/        parallel PDF/CSV/email ingestion, TrueForge Vision OCR (ocr.py + SHA-256 cache), tolerant normalization
├── graph/         rarest-trigram prefiltered SQLite evidence graph, shared-doc detection, provenance
├── context/       O(entity) indexed BM25 + priority-budgeted context packs, head+tail excerpts, receipts
├── fintools/      exact Decimal rupees, day-first dates, FIFO allocation, MSMED s.16 compound interest
├── verify/        strict verbatim citation grounding and canonical SHA-256 findings hash
├── actions/       append-only mock action ledger (actions.jsonl)
├── router/        Finance-Aware 4-tier OpenAI-compatible model router (SA 320 materiality, risk class, vision, failover)
├── mcp/           thread-safe (RLock) FastMCP server, stage machine, Bearer auth, restore_run
├── auth.py        optional Neon Postgres firm sign-in, session cookies, and client/review ownership gate
├── workspace/     all-year client workspaces: store, email/CSV/Tally intake, daily check, ops (Mark Paid, OCR bill scan, 12-month FY tracker, Neon/local alerts), Resend/SMTP + webhook mailer
├── app_api.py     domain-agnostic REST API (/api/health, /api/cases, ZIP upload, /api/run, /api/doc)
└── eval/          headless benchmark runner, 4-rung ablation ladder, report generator, spend tracker

domains/
└── msme_43bh/                   ← MSME payment-compliance domain pack
    ├── domain.yaml   input schema, spreadsheet aliases, PDF content_patterns, graph identifiers, pack spec
    ├── plugin.py     DomainPlugin impl: anomalies, ownership/sender guards, Clause 22 & MSME-1, lineage
    ├── adapter.py    bridges normalized rows + recorded facts to rules.py
    ├── extract.py    content-based doc classifier, fail-safe email/certificate triage, injection scanner
    ├── rules.py      deterministic MSMED s.15 + IT Act 2025 s.37(2)(g) rule engine
    ├── oracle/       independent zero-shared-code reference implementation (verified by 10-bug mutation suite)
    ├── generator/    synthetic case generator (samples, base, hard, judge set J01–J12, rehearse simulator)
    └── score.py      exact invoice-level & rupee-level scorer against oracle
```

**Swapping to a new finance domain (e.g., trade finance or loan-charges audit):**
- **Reused untouched (~80%):** `harness/` (ingest, evidence graph, context packer, grounding, stage machine,
  actions, router, REST API, eval runner) and the UI shell.
- **Provided by the new domain pack:** `domain.yaml` (tables, identifiers, document types, pack keywords) +
  `plugin.py` / `rules.py` + optional independent `oracle/`.
- **Automated proof:** `tests/test_domain_generality.py` runs a complete **Trade Finance Letter-of-Credit
  Discrepancy (UCP 600)** domain end-to-end through the MCP server with **zero edits under `harness/`** and asserts
  zero MSME schema leaks anywhere in `harness/`.

---

## 8. Scale, Concurrency & Crash-Recovery Engineering

| Layer | Mechanism | Engineering Guarantee |
|---|---|---|
| **Single-pass ingestion** (`harness/ingest/validate.py`, `reader.py`) | `ingest_case()` parses CSVs, emails, and PDFs (via `ThreadPoolExecutor` for ≥ 16 PDFs) once instead of separately for validation and loading; `CaseData.index()` caches O(1) column indexes | Cuts PDF/CSV I/O in half on large folders and eliminates O(N) table scans per entity |
| **Sub-linear evidence graph** (`harness/graph/store.py`) | Rarest-trigram / bigram inverted prefilter + batched `executemany()` SQLite inserts + `links(doc_id)` index + memoized `shared_docs()` | >97% regex skip rate; 100 vendors / 2,000 invoices / 700 docs builds sub-second with 100% brute-force equivalence |
| **Structured budget packer & Coverage Gate** (`harness/context/pack.py`, `harness/mcp/server.py`) | Priority-ordered section budgeting preserves Master, top Correspondence (with vendor-wide 20-day delivery-window fallback and full spare-budget fill), and Gaps while applying 65% head / 25% tail excerpting; batch `expand(doc_ids=[...])` + deterministic Coverage Gate refuse `record_facts` / `verify_findings` until every stubbed flagged doc is read | Oversized entities (e.g. 60 invoices, 16K-char PO, or 30+ emails) never silently truncate signatures, drop keywordless near-delivery rejections, or finalize without full flagged-evidence coverage |
| **Thread safety & checkpoints** (`harness/state.py`, `server.py`) | `threading.RLock` serializes parallel subagent writes; atomic `checkpoint.json` (`os.replace`) written on every state transition + `Run.restore()` crash recovery; `GET /api/health` telemetry | Parallel subagents never corrupt state or `trace.jsonl`, and a server restart mid-review resumes with zero lost subagent work |
