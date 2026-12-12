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
   │  1. validate          harness/ingest/validate.py      schema, dates, references, limits
   ▼
   │  2. ingest            harness/ingest/reader.py        every row and page keeps its location
   ▼
   │  3. evidence graph    harness/graph/store.py          SQLite: docs + links (doc → vendor, doc → invoice)
   ▼
   │  4. first pass        domains/msme_43bh/extract.py    regex drafts with citations + flags
   ▼
   │  5. triage            harness/mcp/server.py           which vendors need the model
   ▼
   │  6. context pack      harness/context/pack.py         per vendor, ≤ 12K chars, ranked, with a receipt
   ▼
   │  7. subagent reads    TrueForge                       one vendor at a time, fresh context
   ▼
   │  8. record_facts      harness/verify/grounding.py     every quote must exist on the cited page
   ▼
   │  9. rules + verify    domains/msme_43bh/rules.py      deterministic; then the findings hash
   ▼
     10. approval          TrueForge                       a person approves the payment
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
- It is **auditable**: every link has a reason (`via`, `value`) that can be shown to a judge.
- It costs **0 model calls** and runs in about a second on the 1,495-invoice base case.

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
one batch read (a lesson from TrueFoundry's "Ask TFY 3× faster" write-up). Anything left out can be pulled with
`expand(doc_id)`, and how often that happens is measured.

### Step 8: grounding
`record_facts` rejects a fact unless its citation is real: a table row that exists, or a quote that appears on the
cited page. A quarantine is accepted only if the cited document really contains instructions addressed to an AI.
This is how a wrong or invented fact is stopped before it can reach a number.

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
| Skills (git-backed), Code Mode, sandbox | ✅ (Daytona configured) | Planned: the rulebook as a skill |
| Generative UI | ✅ | Planned: the evidence card before approval |
| Model routing (Auto / gateway Jev) | ✅ (gateway) | Planned: tiers per role, once the virtual model exists |
| **Evidence graph** | — | ✅ ours |
| **Context packs with budgets, receipts and gaps** | — | ✅ ours |
| **Deterministic first pass and triage** (model only where judgement is needed) | — | ✅ ours |
| **Grounding checks** on every recorded fact | — | ✅ ours |
| **Workflow state machine** (tools refuse to run out of order) | — | ✅ ours |
| **Rules engine and independent oracle** | — | ✅ ours |
| **Domain packs** (`domain.yaml` + plugin): swap the finance task without touching the harness | — | ✅ ours |
| **Benchmark ladder** (no AI → single prompt → … → full harness) | — | ✅ ours |

In one line: **TrueForge runs the agent safely; our harness decides what the agent sees, what it is allowed to do
next, and what counts as evidence.**

---

## 5. Known weaknesses (from the hard-case run) and the fixes planned

| Weakness | Evidence | Fix |
|---|---|---|
| `verify_findings` returned 114,000 characters on the hard case | One call, repeated in context | Compact summary in the response; full lists written to files |
| 74 `get_context_pack` calls for 30 vendors | Subagents and the root re-read packs | Cache per vendor; a repeat call returns a short reminder |
| 42 `expand` calls | Packs missed needed text on new layouts | Include full text for short documents; rank amendment emails into the terms section |
| A prose certificate recorded as "missing" (20 invoices held wrongly) | H15 | Instruction plus a server check: a certificate document that exists cannot be recorded as absent |
| An amendment agreed by email was missed (4 invoices) | H16 | Rank "revise terms / confirmed" emails into the pack's terms section |
| 3.1M input tokens, 12 minutes on the hard case | Runner log | All of the above; target under 2 minutes and about 10× fewer tokens |
