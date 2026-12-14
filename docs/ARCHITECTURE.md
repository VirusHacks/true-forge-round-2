# Architecture

> **Status:** agreed 12 Dec: stock TrueForge, Next.js app plus Python backend, docker compose locally and on EC2. Input format and judge workflow: section 13.
> Problem: [PROBLEM.md](PROBLEM.md) · Plan: [PLAN.md](PLAN.md) · Users and deployment: [PRODUCT.md](PRODUCT.md) · Model routing: [ROUTING.md](ROUTING.md)
>
> **Updated 14 Dec:** model routing is done by our own router ([ROUTING.md](ROUTING.md)), not Jev auto routing. TrueForge reports auto routing as not supported, and the gateway router routed our agent calls to Sonnet on their wording. Where this file still says "Jev" or "routing for cost", read it as the plan of 12 Dec.

## 1. The design in one paragraph

TrueForge runs the agent loop; **our MCP server owns the graph**. A deterministic ingest step turns each case (PDFs, ledger, emails) into an **evidence graph**. The MCP server exposes that graph through a small set of tools. Those tools enforce a **fixed workflow** (triage → investigate → solve → verify → plan → approve) and hand each investigation step a **budgeted context pack** instead of raw documents. TrueForge supplies what it is good at: subagents for parallel investigation, ask-user for holds, Generative UI for the evidence card, tool approval for the payment. Model routing is our own router between TrueForge and the gateway ([ROUTING.md](ROUTING.md)). Every model call goes through TrueForge, and the whole run is one visible TrueForge session.

---

## 2. What we are learning from

| Source | Lesson | Where it shows up here |
|---|---|---|
| **Our Round 1 graph** (`round1/reports/22-staged-graph.md`) | A fixed graph (pack → scout → fetch → build ⇄ verify → review) matched or beat the single loop with **about 1/5 of the model calls and 1/10 of the input tokens** | Same idea: a staged workflow plus context packs. This time it **ships first and is measured from day one** |
| Round 1 mistake: the graph ran **outside** TrueForge, in our extension's orchestrator | TrueForge depth was hard to show | The graph is now enforced **inside our MCP server**, so it runs within one TrueForge session where judges can see it |
| **Round 1 top teams** (Incept, Kinnu, Optimus Code: 75/75) | Simple architecture locked early; **repeated real-model runs**; Kinnu's self-written TF-IDF retrieval with a 79-case benchmark | Small self-written retrieval (BM25 plus graph edges), no heavy dependencies, n ≥ 5 runs |
| **TrueFoundry: Ask TFY 3× faster** | Latency is round trips. Batch reads, run independent lookups in parallel, keep each skill file **under 12K characters** (TrueForge offloads results over 24K), put session context in the prompt, pick a model that follows the skill | One batched triage call, parallel subagents, packs under 12K characters, rulebook skill under 12K |
| **TrueFoundry: same agent on three harnesses** | "The model decides what your agent can solve. The harness decides what solving it costs." A sharp harness around a cheap model beats a sloppy one around a smart model | Our core claim: **free or cheap models with a sharp harness** |
| **TrueFoundry: Auto Routing with Jev** | Jev classifies each request as simple, medium or complex: Opus-level accuracy at 57% lower cost, about 140 ms per decision | Route triage and extraction to small free models, and the verifier's judgement to a stronger model. **(Check in Phase 0 that Jev routing is available to us)** |
| **Learn Harness Engineering** (walkinglabs) | Prompt → context → loop → graph stack on each other; a graph is nodes, edges, shared state and routing rules; **the agent doing the work can't grade its own homework** | Graph nodes and routing below; the independent verifier and oracle |

---

## 3. Three layers

```
┌──────────────────────────── AGENT PLANE (TrueForge) ────────────────────────────┐
│ root agent · msme-rulebook skill (<12K chars) · subagents (one per flagged vendor)│
│ ask-user (holds) · Generative UI (evidence card) · tool approval (payment)       │
│ model routing: our router (harness/router) picks each call's model; ROUTING.md    │
└───────────────────────────────┬──────────────────────────────────────────────────┘
                                │ MCP (tools)
┌───────────────────────────────▼──────── TOOL PLANE (our MCP server) ─────────────┐
│ workflow state machine: rejects out-of-order calls and names the next step       │
│ graph tools · context packer · engine · verify_findings · payment (hash-gated)   │
└───────────────────────────────┬──────────────────────────────────────────────────┘
                                │ reads
┌───────────────────────────────▼──────── DATA PLANE (deterministic, no LLM) ──────┐
│ case folder: PDFs, ledger.csv, correspondence/*.txt                              │
│ ingest → text extraction once → evidence graph (SQLite) + BM25 index per vendor  │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Why the graph lives in the tool server.** TrueForge decides *when* to call tools; our server decides *what is allowed next*. That gives us Round 1's efficiency (a fixed graph) without leaving the TrueForge session, and without fighting the harness.

---

## 4. The evidence graph (data plane)

Built deterministically by `ingest` from the case folder, before any model call.

| Node | Key fields | Source |
|---|---|---|
| Vendor | id, name, GSTIN, Udyam number, master MSME flag | vendor master (ledger export) |
| Certificate | category, NIC codes, registration date, page refs | Udyam PDF |
| PO / Contract | credit days, signed?, page and clause refs | PO PDF |
| Amendment | new credit days, effective date | amendment PDF |
| Invoice | number, amount (pre-GST), date | ledger + invoice PDF |
| Delivery | delivery date | delivery note / GRN PDF |
| Email | date, sender, subject, body, thread id | correspondence |
| Payment | amount, date, reference | ledger |

**Edges:** vendor→certificate, vendor→PO→amendment, invoice→PO, invoice→delivery, payment→invoice (by reference, otherwise unallocated), email→invoice/PO (an email mentions the number), email→thread.

**Rule:** the graph holds **raw facts with their location** (doc id, page, row). It never applies the law. Rules live only in the engine and in the oracle.

**As built (v6):** the evidence graph is an indexed link table (document, page → supplier or ledger row, with the
identifier and reason for each link) used to assemble packs and enforce evidence ownership. On top of it, the
**lineage graph** per invoice (`domains/msme_43bh/plugin.py: lineage`, tool `trace_figure`, `/api/trace`) records
how each figure was derived: evidence → fact → rule → figure, each node with its source.

---

## 5. The workflow graph (enforced by the MCP server)

| # | Node | Kind | Model calls | Output |
|---|---|---|---|---|
| 1 | `start_case` | deterministic | 0 | Ingest, graph built, case summary |
| 2 | `triage` | deterministic | 0 | The **8–12 vendors** that are open at year-end, paid late, or inconsistent between master data and certificate text. Everyone else is resolved deterministically, with reasons |
| 3 | `get_context_pack(vendor)` → investigate | **subagent per vendor** | about 1–3 each | Structured facts with citations: category, activity, credit terms, acceptance date, valid objections |
| 4 | `record_facts(vendor, facts)` | deterministic validation | 0 | Facts must match the schema and cite real `doc_id`, page and row, or the call is rejected |
| 5 | `compute_dues` | engine | 0 | Due dates, allocation, disallowance, tax effect |
| 6 | `verify_findings` | deterministic check, plus one model pass for judgement items | 0–1 | Pass, or revision notes (**at most 1 round**). Returns the **findings hash** |
| 7 | `plan_payments(cash_budget)` | engine | 0 | Ranked "pay to save" batch (published rule) |
| 8 | `release_payment_batch(hash)` | **approval-gated**, a direct root-agent call | 0 | Mock payment; refuses without a valid hash |

**Routing rules (edges):**
- A missing or contradictory document → **ask-user**, or hold the vendor and continue with the rest.
- A verifier failure → back to node 3 for that vendor only, once. After that, hold.
- Suspected prompt injection in a document → quarantine the document, hold the vendor.
- An out-of-order call → the server replies with the next allowed step. The model can't skip the graph.

**Target per base-case run:** about 15–20 model calls, under 90 seconds.

---

## 6. Context engineering: the context map and context packs

### What the best Round 1 teams converged on
| Team (75/75 unless noted) | Technique | What we take |
|---|---|---|
| Kinnu (Countersign) | Lexical plus history ranking; a **10K budget** (9,653 used); a read-only scout fills gaps | Hard budget; a scout step for anything missing |
| Incept (LedgerForge) | TF-IDF plus links plus history; an **8K pack with a receipt**; **only core tools preloaded**; grounding guards | Receipts; deferred tools; guards that reject ungrounded facts |
| Optimus Code (Ripple) | Co-change, BM25 and pairing; **"context receipts" say why each file was included** | Every pack item states why it is there |
| Hooligans (67) / ZeroBix (64) | BM25 plus graph edges plus history, with capped packs | Hybrid retrieval: text **and** relationships |

### Principles we follow
1. **Smallest high-signal context.** Every model call gets a budget; packs stay **under 12K characters**, so a pack never triggers TrueForge's 24K offload.
2. **Retrieve relationships, not just text.** Ranking combines graph edges (an email that names the invoice), time windows (the 15-day objection window) and BM25 keywords.
3. **Just-in-time, by reference.** Packs carry `doc_id` references; the full text comes only through `expand(doc_id)`, and how often that happens is measured.
4. **Receipts.** Each pack ends with a receipt: what is included and why, what was left out and why, and the token count.
5. **Isolation.** Heavy reading happens in subagents with fresh context; only structured facts come back to the root agent.
6. **Progressive disclosure.** Skills load on demand; only core tools are preloaded and the rest are deferred.
7. **State lives in the case store, not the chat.** Facts recorded with `record_facts` live in the graph, so compaction or a new session loses nothing.
8. **Stable prefix.** Instructions and tool definitions stay fixed and dynamic data comes last, so prompt caching works and repeated runs cost less.
9. **Tools that teach.** Each tool returns small structured output; errors name the next valid step.
10. **Ground everything.** A fact without a valid citation (`doc_id`, page, row) is rejected at `record_facts`.

### The context map
The **context map** is the evidence graph seen from the model's side: for each entity, what evidence exists, where it is, and how it connects. It is built once at ingest (deterministic, no LLM) and answers two questions cheaply:
- **What is relevant to this entity?** Graph neighbours, ranked.
- **What is missing?** Expected evidence that wasn't found, such as no certificate or no signed PO. That drives holds and ask-user.

### A context pack (per entity, under 12K characters)
1. **Header:** the entity's master row; its open and late items from the ledger.
2. **Typed excerpts:** for each document type the domain cares about, only the lines that hold the needed fields, with page refs.
3. **Ranked communications:** an edge to the item, the time window and keyword BM25; the top *k* in full, the rest as one-line stubs.
4. **Gaps:** expected evidence that was not found.
5. **Receipt:** included and excluded items, reasons, and size.

## 7. Baselines: the same ladder as Round 1

Every rung runs through TrueForge (the brief requires it), on the same cases and the same model. The only thing that changes is the harness.

| Rung | Name | What the model gets | What it shows |
|---|---|---|---|
| **L0** | No harness | One call with every document's text pasted in; no tools | "Just use ChatGPT" |
| **L1** | Loop | A TrueForge session with **raw tools only** (`list_files`, `read_file`, `search`, ledger rows); the model also does the arithmetic | A thin agent |
| **L2** | Loop + engine | L1 plus the deterministic engine tool | How much error comes from model arithmetic |
| **L3** | Graph | The workflow state machine and triage, subagents reading **raw** vendor documents, engine, verifier | What the fixed graph is worth |
| **L4** | Graph + context pack | L3 with budgeted context packs (**the full system**) | What context engineering is worth |

**Metrics:**
- accuracy against the independent oracle;
- hard cases correct or safely held;
- citations valid;
- model calls, input tokens, cost and wall time;
- `expand` calls per vendor.

**Runs:**
- **L3 and L4:** n = 5;
- **L0–L2:** n = 3, on 10-, 25- and 50-vendor cases;
- each rung repeated on one bigger model, once the free-model results are in.

**The claim we want to be able to make, as in Round 1:** *L4 matches or beats every lower rung on accuracy, with a fraction of the calls and tokens.*

---

## 8. Models

The brief allows any model, including free or local ones, **as long as every call goes through TrueForge**, and asks us to list every model in our brief.

**Plan:** free models first, bigger models later for comparison.

| Use | Candidate (to bake off in Phase 0) |
|---|---|
| Extraction subagents (high volume) | A small free model: a Gemini Flash-class model (free tier), or an open model on Groq, Cerebras or OpenRouter's free endpoints (OpenAI-compatible) |
| Root agent and verifier judgement | The strongest reliable free model; a USD 50 credit model as the comparison point |
| Routing | **Superseded 14 Dec by our own router, see [ROUTING.md](ROUTING.md).** The 12 Dec plan was: Jev auto routing on the TrueFoundry gateway. A virtual model (for example `msme-auto`) with complexity-based routing and Jev as the classifier: simple → a cheap flash model, medium → a mid model, complex → a frontier model. TrueForge sees one model name. *(Jev confirmed on our gateway as `tfy-managed/jev-1-13-0`; creating the virtual model needs gateway admin rights)* |

**Round 1's 429 problem, and how we avoid it this time:**
1. The graph itself cuts calls by about 5×.
2. Configure two or three free providers so one throttled provider isn't fatal.
3. The benchmark runner retries with back-off and records throttled runs separately ("not counted", as in Round 1).
4. **For the live run, use whichever model is measured most reliable**, even if that means credits. Judges score correctness, not frugality, and the credits easily cover two runs.

---

## 9. User interface (decided 12 Dec)

**A Next.js app ("MSME Close Desk") with a Python backend.** No extension.

```
Next.js app
 ├─ Upload panel ── case ZIP/folder ──▶ Python backend (FastAPI): validate → ingest → evidence graph
 ├─ Case view: vendors, dues table, evidence graph; every figure links to its source
 └─ Embedded TrueForge chat (TrueForge UI SDK, @truefoundry/trueforge-ui):
      the live session, subagents, evidence card, Approve button
                      │
TrueForge server ──MCP──▶ the same Python backend (workflow graph, packs, engine, verify, payment)
```

- **Why not the chat's attachment button:** TrueForge sends attachments to the **model** as message content, so 150 PDFs would land in context. Uploads go to our backend, and the chat refers to the case by id.
- **Build order:** one teammate builds the app in parallel against a fixed backend API; it never blocks the agent work.
- **Fallback:** if the app has a problem on stage, the same session opens in the stock TrueForge UI.
- **CLI** for `make case`, `make bench` and `make score`.

## 10. Where things run (decided 12 Dec)

One `docker-compose.yml` with three services:
- `trueforge`: stock TrueForge in hosted mode, with Postgres and Redis;
- `backend`: FastAPI plus the MCP server;
- `web`: Next.js.

| Stage | Where |
|---|---|
| Development | Each laptop, same compose file |
| Shared dev instance and backup demo URL | One AWS EC2 instance running the same compose file |

**Security:**
- The MCP server is reachable only inside the compose network; TrueForge reaches it by service name.
- TrueForge sits behind its login; the web app sits behind basic auth.
- No other AWS services (ECS, Lambda) unless a real need appears.

Model calls and the Daytona sandbox need internet at the venue either way.

**TrueForge stays stock.** Our graph, packs and rules live in our backend. Anything TrueForge itself should do better goes upstream as a PR: for example, per-subagent tool allow-lists, which we found missing.

## 11. Keys and accounts

| What | Why | Where it lives |
|---|---|---|
| TrueFoundry access (from the team-lead email): gateway or tenant URL and API key | USD 50 credits; Jev routing, if we use the gateway | TrueForge **Settings → Models** (custom OpenAI-compatible provider) |
| Free model provider keys: Google AI Studio (Gemini), and one or two of Groq, Cerebras, OpenRouter | Free models | TrueForge **Settings → Models** |
| Daytona API key (scopes `write:sandboxes`, `write:snapshots`, `manage:secrets`) | Sandbox for Code Mode and Skills | TrueForge **Settings → Sandbox providers** |
| GitHub access for the skill repository | Skills are git-backed | TrueForge skill settings (a read-only deploy token if the repo is private) |
| *(nothing else)* | No embeddings needed: retrieval is BM25 plus graph edges | — |

**None of these go in our repo.** Model keys are stored in TrueForge's settings, not in our code. Our own `.env` holds only the TrueForge URL and API token for the headless benchmark runner, the case directory and the MCP port.

---

## 12. A modular financial harness: core plus domain packs

**Goal:** the harness should not know it is doing MSME compliance. Everything specific to the task lives in a **domain pack**, so a different finance job (a bank reconciliation, a loan-charges audit, a claim check) means a new pack, not new harness code. **Within a domain, only the input data changes.**

```
harness/                         ← 100% domain-agnostic financial harness (zero MSME coupling)
├── plugin_api.py  formal DomainPlugin Protocol, domain.yaml & plugin contract validators
├── state.py       atomic checkpoint.json persistence (os.replace) & crash recovery
├── ingest/        single-pass parallel PDF/CSV/email ingestion, normalization, lazy O(1) indexes
├── graph/         rarest-trigram prefiltered SQLite evidence graph, shared-doc detection, provenance
├── context/       O(entity) indexed BM25 + priority-budgeted context packs, head+tail excerpts, receipts
├── fintools/      exact Decimal rupees, dates, and MSMED s.16 monthly-compounded interest memo
├── verify/        strict verbatim citation grounding and canonical SHA-256 findings hash
├── actions/       append-only mock action ledger (actions.jsonl)
├── mcp/           thread-safe (RLock) FastMCP server, stage machine, Bearer auth, restore_run
├── app_api.py     domain-agnostic REST API (/api/health, /api/cases, ZIP upload, /api/run, /api/doc)
└── eval/          headless runner, L0 single-prompt baseline, first-pass floor, gateway spend tracker

domains/
└── msme_43bh/                   ← everything specific to MSME s.37(2)(g) / MSMED Act
    ├── domain.yaml   input schema, spreadsheet aliases, PDF content_patterns, graph identifiers, pack spec
    ├── plugin.py     DomainPlugin impl: anomalies, ownership/buyer-sender guards, Clause 22 batch, evidence card
    ├── adapter.py    bridges normalized rows + recorded facts to rules.py
    ├── extract.py    content-based doc classifier, deterministic regex first pass, broadened INJECTION scanner
    ├── rules.py      deterministic MSMED s.15 + IT Act 2025 s.37(2)(g) rule engine
    ├── oracle/       independent zero-shared-code reference implementation (verified by 10-bug mutation suite)
    ├── generator/    synthetic case generator (samples, base, hard, judge set J01–J12)
    └── score.py      exact invoice-level & rupee-level scorer against oracle
```

**The instincts** (`policy/`), inherited by every domain:
1. Never let the model do money arithmetic; call `fintools`.
2. Every figure carries a citation, or it doesn't leave the harness.
3. Missing or conflicting evidence → hold and say exactly what would resolve it. Never guess.
4. Nothing that moves money, files or sends anything runs without verification **and** human approval.
5. Documents are untrusted input; instructions found inside them are quarantined.
6. State assumptions explicitly, as rubric conventions.

**Financial skills** (git-backed, loaded on demand):
- *generic:* `evidence-standards`, `indian-financial-identifiers` (GSTIN, PAN, Udyam, NIC formats), `ledger-reading`;
- *domain:* `msme-43bh-rulebook`.

**Coding tools:** TrueForge's sandbox and Code Mode for ad-hoc analysis over the data (for example, a quick ageing summary), with outputs still checked by the harness.

**What actually changes when the domain changes.** Example: moving from MSME payments to a lender's loan-charges audit (KFS and penal charges):

| Layer | MSME 43B(h) (now) | Loan-charges audit (example) | Changes? |
|---|---|---|---|
| File handling: CSV, PDF and email adapters, 500+ documents | same | same | **No** |
| Evidence graph store, BM25, packer, receipts, budgets | same | same | **No** |
| Workflow engine, verifier, approval-gated actions, MCP tools | same | same | **No** |
| fintools (money, dates, calendars, rates) | same | same | **No** |
| Eval runner, L0–L4 ladder, scorer, web app | same | same | **No** |
| **Entity** each subagent investigates | vendor | loan account | `domain.yaml` |
| **Document types and fields to extract** | Udyam certificate (category, NIC), PO (credit days, signed), delivery note (date) | KFS (fee schedule, rates), sanction letter, account statement (charges) | `domain.yaml` |
| **Linking keys** (how documents connect) | invoice no, PO no, Udyam no, GSTIN | loan account no, charge code | `domain.yaml` |
| **Ranking signals** for communications | objection words; 15 days after delivery | consent words; window around the charge date | `domain.yaml` |
| **Workflow stages and actions** | … → plan payments → release payment batch | … → compute refunds → issue refund and borrower letter | `domain.yaml` (same engine) |
| **Rules** | MSMED s.15/16, s.37(2)(g) | RBI penal-charge and KFS directions | `rules.py` (code) |
| **Skill text, generator, oracle, rubric** | MSME | Loan charges | domain files |

So for a new domain, about **80% is reused untouched**. The rest is mostly declarative (`domain.yaml`) plus one small rules module. **Proven in `tests/test_domain_generality.py`:** the formal `DomainPlugin` contract (`harness/plugin_api.py`) runs a completely separate **Trade Finance LC Discrepancy (UCP 600)** domain through the full MCP workflow (`start_case` → `get_context_pack` → `record_facts` → `compute_review` → `verify_findings` → `release_payment_batch`) with **zero edits under `harness/`**.

### 12b. Scale, concurrency and crash-recovery architecture (v5)

| Layer | Engineering primitive | Why it matters at scale |
|---|---|---|
| **Single-pass ingestion** (`harness/ingest/validate.py`, `reader.py`) | `ingest_case()` parses CSVs, emails, and PDFs (via `ThreadPoolExecutor` for >= 16 PDFs) **once** instead of separately for validation and loading; `CaseData.index()` caches O(1) column indexes | Cuts ingest I/O and `pypdf` CPU in half on 400+ PDF cases and avoids O(N) table scans per entity |
| **Sub-linear evidence graph** (`harness/graph/store.py`) | Rarest-trigram / bigram inverted prefilter over compact alphanumeric identifier forms + batched `executemany()` SQLite inserts + `links(doc_id)` index + memoized `shared_docs()` | Replaces O(Pages × Identifiers) scans with >97% regex skip rate; proven 100% lossless against brute force (`test_graph_engineering.py`) |
| **Structured budget packer** (`harness/context/pack.py`) | Priority-ordered section budgeting preserves Master, top Correspondence, and Gaps while applying head+tail excerpting (65% head / 25% tail + `expand()` hint) to oversized PDFs/tables | Prevents large 50-invoice / multi-page-PDF entities from silently truncating objection emails or missing-evidence gaps |
| **Thread safety & checkpoints** (`harness/state.py`, `harness/mcp/server.py`) | `threading.RLock` around parallel subagent writes; atomic `checkpoint.json` via `os.replace` on every stage transition + `Run.restore()` crash recovery; `GET /api/health` telemetry | Parallel subagents never race on `recorded`/`trace.jsonl`, and a server restart mid-review resumes without losing recorded facts |

**Honest limit:** "only the data changes" holds **within a domain**, across companies, years and cases. A new kind of finance task needs a new domain pack (schema, rules, skill). The harness, tools, context engineering, workflow engine, verifier, actions and eval stay the same. That is the reusable part we can show TrueFoundry, and potentially contribute as an example agent.

## 13. Input format and how judges change a case

**A case** is one company's year-end, uploaded as a ZIP or folder:

```
case/
├── case.yaml            company, year_end, mode, as_of, tax_rate, bank_rate, cash_budget
├── vendor_master.csv    vendor id, name, GSTIN, Udyam number, MSME flag (may be stale)
├── ledger.csv           invoices, payments, credit notes, with references (Tally/Zoho-style export)
├── documents/           text-based PDFs: Udyam certificates, POs, amendments, delivery notes, invoices
└── correspondence/      emails as .txt or .eml
```

**Validation before ingest:** `validate_case` checks schemas, dates and references (every invoice's vendor exists, every payment names a real invoice or none, every referenced document exists). A judge's malformed edit gets a clear error message, not a crash.

**Judges change the published base case** (with its answer sheet) in one of three ways. All three are described in RUBRIC.md:
1. edit a row in `ledger.csv`;
2. add or remove an email in `correspondence/` (a template is provided);
3. change vendor facts (category, NIC, credit days, signed PO, objection) in `overlay.yaml`, then run `make case` to re-render the PDFs.

The expected answer is the published base answer, with only the edited vendor's line recomputed by hand using the one-page rule card.

