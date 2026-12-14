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
│ Root orchestrator · parallel subagents (one per flagged supplier) · ask-user (holds)    │
│ Generative UI (5-KPI evidence card) · named-tool approval (payment batch + Form MSME-1) │
│ Git-backed rulebook skill (Daytona sandbox) · paused weekly read-only watch schedule    │
└──────────────────────────────────────────┬──────────────────────────────────────────────┘
                                           │ MCP over HTTP (Authorization: Bearer $MCP_TOKEN)
┌──────────────────────────────────────────▼──────── TOOL PLANE (harness/ MCP + REST) ────┐
│ Enforced stage machine (refuses out-of-order calls) · RLock concurrency safety          │
│ Context packer + receipts · strict verbatim grounding · findings hash · trace_figure    │
│ Atomic crash-recovery checkpoints (checkpoint.json) · optional signal-based router      │
└──────────────────────────────────────────┬──────────────────────────────────────────────┘
                                           │ reads
┌──────────────────────────────────────────▼──────── DATA & RULE PLANE (0 LLM calls) ─────┐
│ Case folder: case.yaml, CSVs (vendor_master, ledger, grn), PDFs, correspondence emails  │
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
| 2 | `expand(doc_id, page)` | Deterministic | Returns full text of one document or page when an excerpt is insufficient |
| 2 | `record_facts(entity_id, facts)` | Grounded validation | Typed schema (`FactsModel`). Refuses ungrounded quotes, cross-supplier documents/emails, invalid buyer-sender objections, dropped POs, or false quarantines (`isError`) |
| 3 | `compute_review` | Deterministic rules | Applies `domains/msme_43bh/rules.py` to all entities; lists any flagged entities still unrecorded |
| 4 | `verify_findings` | Independent checks | Verifies every flagged entity was recorded and every citation is grounded; writes `result.json`, builds the Generative UI evidence card, and returns the canonical SHA-256 `findings_hash` |
| 4+ | `trace_figure(record_id)` | Read-only lineage | Returns the cited derivation chain (evidence → fact → rule → rupee) for any invoice |
| 5 | `release_payment_batch(findings_hash)` | **Approval-gated** | Commits the Clause 22 tax-audit schedule and unpaid late payment batch to the mock ledger; requires TrueForge human approval and matching hash; idempotent; closes review |
| 5 | `file_return(findings_hash)` | **Approval-gated** | Files the half-yearly Form MSME-1 draft return to the mock ledger; requires TrueForge human approval and matching hash; idempotent |

---

## 5. Models & Optional Signal-Based Routing

Every model call routes through TrueForge and the TrueFoundry gateway:
- **Default agent (`msme-review`):** `DeepSeek V4.1 Flash` (fast, ~USD 0.004 per normal case, 100% exact across
  repeated benchmarks).
- **Fallback:** `Claude Haiku 5.5` (separate provider, switchable in one command via `make register MODEL=...`).
- **Optional calibrated router (`msme-review-graph-routed`):** `harness/router/` sits between TrueForge and the
  gateway, routing per call on first-pass flag difficulty, wrapped TrueForge tool refusals, context length, and
  `429/5xx` fallback—calibrated directly from scored runs (`make calibrate`). See [ROUTING.md](ROUTING.md).

---

## 6. Web Application & Deployment

**MSME Close Desk** (`web/`) is a Next.js application backed by the harness REST API (`harness/app_api.py`):
- **Pages:** Overview, Run a review (case shelf, ZIP upload, embedded TrueForge session, live invoice register),
  Suppliers, To do, Audit pack (CSV export & print-to-PDF, model-routing audit), and How it works.
- **Why uploads go to the backend, not chat attachments:** Sending 150 PDFs as chat attachments floods the model
  context. Uploads go to `POST /api/cases/upload` (validated with ZIP-bomb & path-traversal limits), and the chat
  session references only the active case.
- **Deployment:** Run locally with `make trueforge`, `make mcp`, `make web` (plus optional `make router`), or via
  `docker-compose.yml` (`trueforge`, `harness`, `web`, and one-off `setup` container). Inside Compose, `harness`
  is unreachable from outside the internal network and requires `Authorization: Bearer $MCP_TOKEN` on `/mcp`.

---

## 7. Modularity: Domain-Agnostic Core vs Domain Packs

The `harness/` package contains **zero MSME-specific logic, tax laws, or field names**. All task-specific rules,
schemas, and document classifiers live in a domain pack implementing the typed `DomainPlugin` protocol
(`harness/plugin_api.py`).

```text
harness/                         ← 100% domain-agnostic financial investigation harness
├── plugin_api.py  formal DomainPlugin Protocol, domain.yaml & plugin contract validators
├── state.py       atomic checkpoint.json persistence (os.replace) & crash recovery
├── ingest/        single-pass parallel PDF/CSV/email ingestion, normalization, lazy O(1) indexes
├── graph/         rarest-trigram prefiltered SQLite evidence graph, shared-doc detection, provenance
├── context/       O(entity) indexed BM25 + priority-budgeted context packs, head+tail excerpts, receipts
├── fintools/      exact Decimal rupees, day-first dates, FIFO allocation, MSMED s.16 compound interest
├── verify/        strict verbatim citation grounding and canonical SHA-256 findings hash
├── actions/       append-only mock action ledger (actions.jsonl)
├── router/        optional signal-based calibrated OpenAI-compatible model router
├── mcp/           thread-safe (RLock) FastMCP server, stage machine, Bearer auth, restore_run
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
| **Structured budget packer** (`harness/context/pack.py`) | Priority-ordered section budgeting preserves Master, top Correspondence, and Gaps while applying 65% head / 25% tail excerpting + `expand()` pointers to oversized PDFs/tables | Oversized entities (e.g. 60 invoices + 16K-char PO) never silently truncate bottom signatures, objection emails, or missing-doc gaps |
| **Thread safety & checkpoints** (`harness/state.py`, `server.py`) | `threading.RLock` serializes parallel subagent writes; atomic `checkpoint.json` (`os.replace`) written on every state transition + `Run.restore()` crash recovery; `GET /api/health` telemetry | Parallel subagents never corrupt state or `trace.jsonl`, and a server restart mid-review resumes with zero lost subagent work |
