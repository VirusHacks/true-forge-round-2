# Context Engineering & Platform Boundary

> How **MSME Close Desk** constructs small, high-signal, auditable context for every model call—and how
> responsibilities divide cleanly between **TrueForge** and our **domain-agnostic harness**.

---

## 1. Core Idea: Entity Chunking, Not Vector Chunks

Financial compliance cases are naturally organized around **entities** (here: suppliers), not arbitrary token
windows. Instead of splitting PDFs into fixed chunks and retrieving via embeddings, the harness builds a
deterministic **evidence graph** in SQLite that links every ledger row, PDF, and email by exact identifiers
(Udyam number, GSTIN, PO number, invoice number).

For each supplier that requires judgement, the harness assembles a single **context pack** capped at **12,000
characters** (well below TrueForge's 24,000-character response offload threshold), ending with an auditable
**receipt** of everything included, excluded, and missing. Each flagged supplier is investigated in an isolated
TrueForge subagent with fresh context, which submits structured, verbatim-cited facts back to the harness. All
arithmetic and statutory rules run deterministically in code.

---

## 2. End-to-End Context Pipeline

```text
case folder (CSVs, PDFs, emails)
   │  1. single-pass ingest   harness/ingest/validate.py     schema, spreadsheet aliases, parallel PDF text, O(1) indexes
   ▼
   │  2. evidence graph       harness/graph/store.py         SQLite: rarest-trigram prefilter, docs + links + shared-doc detection
   ▼
   │  3. deterministic pass   domains/msme_43bh/extract.py   content-aware PDF classification, regex drafts, fail-safe triage flags
   ▼
   │  4. triage               harness/mcp/server.py          routes only flagged entities to subagents (RLock + atomic checkpoint)
   ▼
   │  5. context pack         harness/context/pack.py        ≤ 12K chars per entity, section-budgeted, head+tail excerpts, receipt
   ▼
   │  6. isolated subagent    TrueForge                      one subagent per flagged entity, parallel execution, fresh context
   ▼
   │  7. grounded record      harness/verify/grounding.py    verbatim quote check, ownership, buyer-sender check, PO completeness
   ▼
   │  8. rules + verification domains/msme_43bh/rules.py     deterministic math + independent oracle; SHA-256 findings hash
   ▼
      9. human approval       TrueForge                      explicit approval for payment batch / Clause 22 and Form MSME-1
```

---

## 3. Why an Identifier Evidence Graph Beats Embeddings

In finance, evidence links by **exact reference**, not semantic similarity:
- **Zero cross-invoice bleed:** An embedding search for *"objection to invoice AWI18/001"* easily retrieves an
  email about `AWI18/002`. An identifier link matches `AWI18/001` (including loose separator variants `AWI18-001`
  and `AWI18 001`) deterministically.
- **Full auditability:** Every edge stores `(doc_id, page, entity, record, via)`, inspectable via
  `graph.link_reasons()`. Any PDF mentioning more than one supplier is flagged by `graph.shared_docs()` and tagged
  `[SHARED with ...]` in the pack.
- **Zero LLM cost & sub-second speed:** A mathematically lossless rarest-trigram / bigram inverted prefilter skips
  >95% of regex evaluations (proven identical to brute force in `tests/test_graph_engineering.py`) and builds a
  100-vendor, 2,000-invoice, 700-document graph in under a second.

---

## 4. Anatomy of a 12,000-Character Context Pack

Each entity's pack is assembled declaratively from `domain.yaml → pack`:

| Section | Contents | Purpose |
|---|---|---|
| **Master record** | Supplier row from `vendor_master.csv` | Shows what the ERP currently claims (to be verified against source PDFs) |
| **Records in period** | Invoices joined with goods receipts (`grn.csv`), referencing payments, and credit notes (with row IDs) | Pre-joined financial data so the model never has to scan CSVs |
| **Unreferenced payments** | Payments with blank invoice reference | Signals Contract Act s.61 FIFO allocation |
| **Documents** | Linked PDFs ordered by kind (prefix match first, `content_pattern` regex fallback for renamed PDFs) | Primary evidence for category, NIC codes, signed terms, and amendments |
| **Correspondence** | Linked emails ranked deterministically; top-ranked in full, remainder as one-line stubs | Surfaces objections and email-agreed term amendments |
| **Gaps** | Expected document types not found for this entity | Makes missing evidence explicit instead of silent |
| **Draft facts & flags** | Output of the deterministic first pass + exact reasons this entity was flagged | Gives the subagent a verifiable starting point |
| **Document allow-list & rules** | Complete list of `doc_id`s belonging to this entity, `FACT_SCHEMA`, and evidence rules | Prevents filename guessing and supplies subagents with self-contained rules |
| **Receipt & coverage** | Included/excluded items with reasons, per-section char counts, truncated docs, budget, and any stubbed flagged docs requiring `expand()` | Full transparency into what the model saw and what must still be expanded |

### Deterministic Email Ranking
```text
score = 3.0 × (mentions an in-period invoice or PO)
      + 2.0 × (sent within 0–20 days of that invoice's goods receipt)
      + 1.5 × (fallback: sent within 0–20 days of any delivery date, even with no invoice ID)
      + BM25(domain objection & amendment vocabulary)
```
This prevents retrieval bias on subtle, keywordless rejections (e.g., *"We cannot proceed with the material supplied yesterday."* with no invoice number or keyword like `"rejected"`): proximity to any delivery date still boosts the email above routine chatter, and unused 12K budget is always filled with remaining emails instead of artificially hiding zero-score mail in stubs.

### Priority-Ordered Section Budgeting
If an entity is unusually large (e.g., 60 invoices and a 16,000-character PO PDF), naive string truncation would
chop off bottom signatures, emails, or gaps. Instead, `harness/context/pack.py` allocates budgets per section:
- **Master record** and **Gaps** are always preserved in full.
- Oversized records or PDF pages use **head+tail excerpting** (65% head + 25% tail so bottom supplier signatures
  survive) with an explicit `expand(doc_id, page=N)` pointer and a `truncated_docs` entry in the receipt.
- Unused budget automatically flows to correspondence (in ranked order, filling spare budget even for score-0 emails)
  before overflowing to compact 1-line stubs.

---

## 5. Five-Layer Grounding & Evidence Completeness on `record_facts`

Evidence **accuracy** (are cited facts genuine?) and evidence **completeness** (did the subagent read every flagged document?) are enforced as two separate deterministic gates. Before any fact enters the case store, `record_facts` enforces five checks (returning `isError` on failure so the subagent corrects itself immediately):
1. **Evidence completeness / Coverage Gate** (`harness/mcp/server.py`): tracks which flagged documents were stubbed due to the 12K pack budget (`pack_stubbed`) and which have been read via `expand(doc_id)` or batch `expand(doc_ids=[...])` (`expanded_docs`, persisted across checkpoints). If any flagged stubbed document remains unread, `record_facts` refuses (`"Rejected; coverage incomplete"`) and `verify_findings` refuses until every flagged overflow document has been expanded.
2. **Strict verbatim grounding** (`harness/verify/grounding.py`): every citation must name an existing table row or
   a verbatim substring on the cited page (no bypasses).
3. **Entity ownership:** cited PDFs **and** emails (`documents/` and `correspondence/`) must belong to this entity
   in the evidence graph.
4. **Domain invariants** (`domains/msme_43bh/plugin.py`): buyer-sender domain verification on objections,
   all-PO completeness, no PO recast as an amendment, no false missing-certificate when a readable Udyam PDF exists,
   and mandatory quarantine when prompt injection is detected.
5. **Immediate verification:** runs `verify_findings`' full citation checks per entity during `record_facts` so
   errors are fixed inside the subagent's own turn rather than failing later.

---

## 6. TrueForge vs Harness Responsibilities

| Capability | Provided by TrueForge | Added by Our Harness |
|---|---|---|
| Agent loop, streaming, retries, compaction | ✅ | Main-thread compaction threshold (>80K tokens) & headless eval runner |
| MCP tool calling, header auth & deferred tools | ✅ | 9 workflow tools, Bearer `$MCP_TOKEN` middleware, selective `preload_tools` (core + approval tools preloaded; `expand`/`trace_figure` deferred) |
| Parallel subagents (isolated context) | ✅ | Self-contained 12K context pack + evidence rules per flagged entity |
| Named-tool human approval | ✅ | Canonical SHA-256 `findings_hash` binding verified output to `release_payment_batch` & `file_return` |
| Non-blocking holds (`ask_user_questions: false`) | ✅ | Missing certificates and data anomalies become named `HELD` items so judged runs require only the two approvals |
| Multimodal `FileContentPart` Vision OCR | ✅ | Dedicated `msme-ocr` agent (`google-gemini/gemini-3-5-flash` + Haiku fallback), SHA-256 cached, `[[ILLEGIBLE]]` fail-closed |
| Generative UI (OpenUI) | ✅ | Pre-computed 5-KPI evidence card (disallowance, tax, s.16 memo, Clause 22, Form MSME-1 V3) |
| Git-backed skills & sandbox | ✅ (Daytona) | Rulebook skill on `msme-review-skills` agent |
| Scheduled background execution | ✅ | Read-only `msme-due-watch` agent on a paused weekly schedule |
| Model gateway & Sessions API | ✅ | Finance-Aware 4-Tier Router (`harness/router`, Tax-At-Risk SA 320 + ±3d boundary + 3-provider failover), 10-model benchmark |
| **Evidence graph & lineage graph** | — | ✅ `harness/graph/store.py` & `trace_figure` |
| **Budgeted context packs with receipts** | — | ✅ `harness/context/pack.py` |
| **Workflow stage machine & crash checkpoints** | — | ✅ `harness/mcp/server.py` & `harness/state.py` |
| **Deterministic rules & independent oracle** | — | ✅ `domains/msme_43bh/rules.py` & `oracle/oracle.py` |
| **Domain-pack modularity (`DomainPlugin`)** | — | ✅ `harness/plugin_api.py` (proven on a 2nd Trade Finance LC domain) |

In one line: **TrueForge runs the agent safely; the harness decides what the agent sees, what it is allowed to do
next, and what counts as verified evidence.**
