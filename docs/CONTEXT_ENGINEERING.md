# How the harness manages context, and what TrueForge gives us

> Plain-language explanation of where every piece of the agent's context comes from, how we keep it small, and
> which parts are TrueForge's versus our own work. Code references are to this repository.

---

## 1. The one-paragraph version

We do **not** chunk documents by token windows, and we do **not** use embeddings or a vector database. A finance
case is naturally organised around **entities** (here: vendors), so we chunk **by entity**. A deterministic ingest
step builds an **evidence graph** in SQLite: every document, email and ledger row, and the identifiers that link them
to a vendor and to an invoice. For each vendor that needs investigation, we assemble a **context pack**: the
vendor's records, its documents, and its emails ranked by relevance, inside a fixed **12,000-character budget**,
ending with a **receipt** of what was included, what was left out and why. The model reads one pack per vendor,
in a subagent with a fresh context, and records grounded facts back into the graph. Everything else (dates,
rupees, rules) is computed by code.

---

## 2. The pipeline, step by step

```
case folder (CSV, PDF, email)
   │  1. single-pass ingest harness/ingest/validate.py      schema, dates, aliases, parallel PDF text, O(1) indexes
   ▼
   │  2. evidence graph     harness/graph/store.py          SQLite: rarest-trigram prefilter, docs + links + shared-doc detection
   ▼
   │  3. first pass         domains/msme_43bh/extract.py    content-aware PDF classification, regex drafts + flags
   ▼
   │  4. triage             harness/mcp/server.py           which entities need the model (RLock + atomic checkpoint.json)
   ▼
   │  5. context pack       harness/context/pack.py         per entity, <= 12K chars, section-budgeted, head+tail excerpts, receipt
   ▼
   │  6. subagent reads     TrueForge                       one entity at a time, fresh context
   ▼
   │  7. record_facts       harness/verify/grounding.py     strict verbatim quote check, ownership, buyer-sender check
   ▼
   │  8. rules + verify     domains/msme_43bh/rules.py      deterministic rules + independent oracle; findings hash
   ▼
      9. approval           TrueForge                       human approves Clause 22 schedule + payment batch
```

### Step 3: the evidence graph (SQLite, built in memory, no model calls)
Two tables:
- `docs(doc_id, kind, title, date)`: every PDF and email.
- `links(doc_id, page, entity, record, via, value)`: a link exists when one of an entity's **identifiers** appears in
  the document's text as a whole word.

The identifiers come from `domain.yaml` (`graph.identifiers`), not from code: the vendor's Udyam number, GSTIN and
name, its PO numbers, and its invoice numbers. Invoice and PO numbers use **loose matching**, so `AWI18/001` also
matches `AWI18-001` and `Inv no. AWI18 001` (added after the hard case showed emails were being missed).

**Why a graph and not chunks or embeddings?**
- Finance evidence is linked by **exact identifiers** (invoice and PO numbers), not by meaning. An embedding search
  for "objection to invoice AWI18/001" can return the objection to AWI18/002; an identifier link cannot.
- It is **auditable**: every link has a reason (`via`, `page`) via `graph.link_reasons()`, and multi-entity PDFs are flagged via `graph.shared_docs()` with `[SHARED with ...]` tags in context packs.
- It costs **0 model calls**, uses a mathematically lossless **rarest-trigram / bigram inverted prefilter** (>95% regex skip rate, proven 100% identical to brute force in `tests/test_graph_engineering.py`), and builds in **under 1 second** even at the 100-vendor, 2,000-invoice, 700-document rubric ceiling.

### Step 6: the context pack
For one vendor, in this order (`domain.yaml → pack`):

| Section | What | Why it's there |
|---|---|---|
| Master record | The vendor master row | What the company *thinks* is true, to be checked |
| Invoices in the period | Each invoice with its goods-receipt date and the payments and credit notes that reference it, each with its ledger row id | The money, already joined, so the model never has to search the ledger |
| Unreferenced payments | Payments with no invoice named | So the model knows allocation applies |
| Documents | The vendor's certificate, POs, amendments, invoices, by type | The evidence the rules need |
| Correspondence | All linked emails, **ranked**; the top 6 in full, the rest as one-line stubs | The judgement calls hide here |
| Gaps | Expected documents that were not found | Missing evidence must be visible, not silent |
| Receipt | Included, excluded and why; character count; budget | So we (and judges) can see exactly what the model saw |

**Email ranking** (all deterministic):
`score = 3 × (mentions one of the vendor's invoice numbers) + 2 × (sent inside the objection window: 0–20 days after
receipt) + BM25(objection vocabulary from domain.yaml)`.
The pack is capped at 12,000 characters: below TrueForge's 24,000-character offload threshold, and two packs fit in
one batch read (a lesson from TrueFoundry's "Ask TFY 3× faster" write-up). PDFs are classified by filename prefix
first and by `content_pattern` regex when renamed. When an entity is oversized (e.g. 60 invoices or a 16K-char PO),
**priority-ordered section budgeting** preserves Master, top Correspondence, and Gaps in full while applying
**head+tail excerpting** (65% head / 25% tail so bottom signatures survive) with explicit `expand(doc_id, page)`
pointers and per-section char counts in the receipt.

**What each agent actually sees (measured in a live hard session, v5):** the main thread gets our instructions
(1,155 tokens), TrueForge's harness prompt (1,302) and the tool definitions (708). **Each subagent gets 0 tokens of
our instructions**: only TrueForge's short harness prompt, the task the main thread writes (about 585 tokens) and
the tool results. So everything a subagent must know travels in the pack:

| Pack tail section | Source | Why |
|---|---|---|
| Draft facts and flags | The deterministic first pass | The model corrects, it does not start from nothing |
| Documents linked to this entity (complete list) | The evidence graph | Stops the model guessing file names or reading other suppliers' mail (seen live: 24 reads, fixed) |
| Fact schema | `FACT_SCHEMA`, also the typed `record_facts` input schema | What to record, in what shape |
| **Evidence rules** | `domain.yaml → evidence_rules` = `skills/msme-rulebook/SKILL.md` | The judgement rules (signed POs, confirmed amendments, buyer objections, current-year category, untrusted documents). One text serves the packs, the TrueForge skill and the single-prompt baseline |

### Step 7: grounding and trust guards
`record_facts` enforces four layers before accepting any fact:
1. **Strict verbatim grounding** (`harness/verify/grounding.py`): every citation must name an existing table row or a verbatim substring on the cited page (no bypasses).
2. **Entity ownership**: cited PDFs **and** emails (`documents/` and `correspondence/`) must link to this entity in the evidence graph.
3. **Domain invariants** (`domains/msme_43bh/plugin.py`): buyer-sender direction check on objections, PO completeness, non-missing certificate guard, and real-injection-text quarantine guard.
4. **Early verification**: runs `verify_findings`' citation checks immediately during `record_facts` so the subagent fixes any error in place.

`record_facts` takes the facts as a typed object (the domain's Pydantic `FactsModel` is its MCP input schema; a JSON
string is still accepted). Every refusal or rejection from any tool is returned with `isError: true`, so TrueForge and
the model both see that the call did not happen.

### Step 8: the lineage graph (explaining a figure)
The evidence graph above links documents to suppliers. The relationships that decide an answer are built per
figure by the domain's `lineage()`: a typed graph **evidence → fact → rule → figure**, every node cited (certificate
→ scope; receipt and objection → acceptance; PO or amendment → credit days; acceptance + credit days → due date;
the payments the engine allocated → allowed or disallowed; s.16 interest). The agent reads it with `trace_figure`,
and the app shows it as "How this was worked out", so a judge's "where did ₹1,80,000 come from?" is answered by
the chain, not by a list of citations.

---

## 3. Round 1 versus now

| | Round 1 (code agent) | Round 2 (finance agent) |
|---|---|---|
| Unit of context | Code symbols and files | Entities (vendors) and their evidence |
| Graph | RepoMap (third-party): symbols and call edges | Our own evidence graph in SQLite: identifier links |
| Ranking | BM25 + RepoMap rank | BM25 + graph edge + time window |
| Pack | Built per task; sizes varied | Per entity, fixed 12K budget, with a receipt and gaps |
| Where the graph ran | In our VS Code extension, outside TrueForge | Inside our MCP server, so the whole run is one visible TrueForge session |
| Dependencies | RepoMap | None beyond the standard library and pypdf |

---

## 4. What TrueForge gives us, and what we add

| Capability | From TrueForge | Our addition |
|---|---|---|
| Agent loop, model calls, retries, streaming | ✅ | Configuration (retries, timeouts) and a headless runner for benchmarks |
| MCP tool calling | ✅ | The seven tools, their schemas and their order |
| Subagents (parallel, isolated contexts) | ✅ | **What each subagent is given**: one vendor's pack, not a search problem |
| Human approval of a tool call | ✅ | A **findings hash** so the approved call matches the verified result exactly |
| Ask-user | ✅ | When to use it: missing certificates, nothing else |
| Context compaction, large-response offloading | ✅ | Packs sized to stay under the offload threshold |
| Skills (git-backed), Code Mode, sandbox | ✅ (Daytona configured) | ✅ Built: `msme-review-skills` agent with git-backed `skill/msme-rulebook` |
| Generative UI (OpenUI) | ✅ | ✅ Built: 5-KPI evidence card (incl. s.16 memo) + Clause 22 schedule before approval |
| Read-only scheduled watch & deferred loading | ✅ | ✅ Built: `msme-due-watch` (`@read-only`, `--with-watch`) and selective `--deferred` preloading |
| Model routing (Auto / gateway Jev) | ✅ (gateway) | Gateway models registered; `make register MODEL=...` switches in one command |
| **Evidence graph** (rarest-trigram prefiltered SQLite) | — | ✅ ours (`harness/graph/store.py`) |
| **Context packs with section budgets, receipts and gaps** | — | ✅ ours (`harness/context/pack.py`) |
| **Deterministic first pass and triage** (model only where judgement is needed) | — | ✅ ours |
| **Grounding, ownership & buyer-sender checks** on every recorded fact | — | ✅ ours (`harness/verify/grounding.py`, `plugin.py`) |
| **Workflow state machine, RLock & atomic crash checkpoints** | — | ✅ ours (`harness/mcp/server.py`, `harness/state.py`) |
| **Rules engine, independent oracle & 10-bug mutation suite** | — | ✅ ours (`rules.py`, `oracle.py`, `test_mutation.py`) |
| **Domain packs** (`DomainPlugin` protocol + `domain.yaml`) | — | ✅ ours (`harness/plugin_api.py`, proven on a 2nd Trade Finance LC domain in `test_domain_generality.py`) |
| **Benchmark ladder** (no AI → single prompt → … → full harness) | — | ✅ ours |

In one line: **TrueForge runs the agent safely; our harness decides what the agent sees, what it is allowed to do
next, and what counts as evidence.**

---

## 5. Early hard-case weaknesses (v0) — all resolved in v1–v5

| Weakness (seen in v0) | Evidence | Resolution (implemented & tested) |
|---|---|---|
| `verify_findings` returned 114,000 characters on the hard case | One call, repeated in context | ✅ Compact summary returned; full lists written to `changed.json` / `batch.json` |
| 74 `get_context_pack` calls for 30 vendors | Subagents and root re-read packs | ✅ Cached per entity and returned in full (a stub broke isolated subagents in v1) |
| 42 `expand` calls | Packs missed needed text on new layouts | ✅ Full text for normal docs; head+tail excerpting + `content_pattern` classification for renamed/large PDFs |
| A prose certificate recorded as "missing" (20 invoices held wrongly) | H15 | ✅ Server guard refuses missing-certificate while a readable Udyam PDF exists |
| An amendment agreed by email was missed (4 invoices) | H16 | ✅ Expanded objection/terms BM25 keywords + early `record_facts` verification |
| 3.1M input tokens, 12 minutes on the hard case | v0 runner log | ✅ Cut to 94 s and 704K tokens in v2 (see `docs/EVALUATION.md`) |
