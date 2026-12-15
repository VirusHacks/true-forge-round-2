# How We Built It — The Engineering Decision Story

> Every major architectural choice in **MSME Close Desk** came from hitting a real failure mode on real numbers,
> measuring alternatives live, and keeping only what proved itself in recorded run logs. Every claim below links
> directly to committed, replayable `runs/*.jsonl` verification logs in this repository.

---

## 1. Why a Harness Instead of One Prompt or Bare TrueForge

**Started with:** Giving a strong LLM (and then bare TrueForge) the case files and statutory instructions directly.

**Problem we hit:** Small 4-invoice demos looked fine (though **0% cited**), so it was tempting to stop there. The moment we scaled to **600 real invoices** (`cases/hard`, 30 suppliers with messy PDFs and emails), both collapsed completely — single-prompt scored **0 / 600**, and bare TrueForge burned **993 seconds (16.5 minutes) and $0.86** before erroring out at **0 / 600**. Even on 12-invoice `hard-2`, a single prompt made **2 silent financial errors**.

**Final architecture:** Split responsibilities cleanly — **AI reads unstructured prose & scans; deterministic Python (`rules.py` + independent `oracle.py`) does 100% of tax math; TrueForge orchestrates isolated parallel subagents and human approvals.**

| Case | Rung 1: No AI (regex + rules) | Rung 2: Pure AI (1 prompt) | Rung 3: Bare TrueForge | **Rung 4: TrueForge + Harness** | Raw Log |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `samples/G2` (4 inv) | 3/4 (1 unsafe) | 4/4 (0% cited) | 4/4 (0% cited) | **4/4** (100% cited · $0.007) | [`runs/ladder.jsonl`](../runs/ladder.jsonl) |
| `hard-2` (12 inv) | 7/12 (3 unsafe) | 10/12 (2 silent errors) | 12/12 (0% cited) | **12/12** (100% cited · $0.021) | [`runs/ladder.jsonl`](../runs/ladder.jsonl) |
| **`hard` (600 inv)** | 🟠 100/600 (2 unsafe) | ![0/600](https://img.shields.io/badge/0%2F600-75s-DC2626?style=flat-square) | ![0/600](https://img.shields.io/badge/0%2F600-993s%20%7C%20%240.86-DC2626?style=flat-square) | ![600/600](https://img.shields.io/badge/600%2F600%20EXACT-63s%20%7C%20%240.077-16A34A?style=flat-square) | [`runs/ladder.jsonl`](../runs/ladder.jsonl) |

**Bonus result — 64× model cost drop:** Because the harness carries accuracy, `DeepSeek V4.1 Flash` (`54/54` exact, $0.18–$0.21 per 18 cases) and `GLM 5.3 Flash` (`18/18` exact, $0.13–$0.14) matched `Claude Opus 5.5` ($11.52) with **0 unsafe errors** ([`runs/models-v6.jsonl`](../runs/models-v6.jsonl), [`runs/final-20261214/judged.jsonl`](../runs/final-20261214/judged.jsonl)). When cheaper models slipped on two edge cases (`MiniMax` on an injection, `gpt-oss` on an email amendment), we turned both into deterministic MCP guards and re-verified `MiniMax` at **3 / 3 exact** ([`runs/guards-v10.jsonl`](../runs/guards-v10.jsonl)).

---

## 2. Retrieval Evolution: Embeddings → Zero-Embedding Trigram Graph + BM25 + Coverage Gate

**Started with (considered):** Standard vector-embedding RAG (`embed chunks → cosine similarity top-k`) or stuffing all company PDFs into a long context window.

**Problems we hit:**
1. **Cross-supplier bleed:** Semantic similarity pulls Supplier A's 45-day PO into Supplier B's context (catastrophic in tax audits).
2. **Brittle accounting IDs:** Embeddings and word tokenizers struggle with exact Indian accounting identifiers that change punctuation across PDFs (`AWI18/001` vs `AWI18-001` vs `AWI18 001` vs `UDYAM-MH-26-0040004`).
3. **Naive regex doesn't scale:** Scanning every page against every identifier is $O(\text{Pages} \times \text{Identifiers} \times L_P)$ — 12 billion character checks on a 2,000-page / 3,000-anchor ERP!
4. **Tail truncation & retrieval bias:** Blind truncation chops off bottom PO signature blocks (`_____ (not signed)`), and pure keyword BM25 can score a subtle email (*"We cannot proceed with the material supplied yesterday."*, no `"rejected"` keyword, no invoice ID) at `0.0` or hide overflow emails in stubs.

**How we solved each one deterministically (0 embeddings, 0 GPU cost):**

| Step | What we built | Why it won |
| :--- | :--- | :--- |
| **1. Rarest-Trigram SQLite Evidence Graph** (`harness/graph/store.py`) | Compacts alphanumeric text, indexes **only the single rarest 3-gram** per identifier (2-gram for 2-char IDs), verifies hits with exact boundary regex | **Mathematically lossless** (0 false negatives), **>97% regex skip rate**, linear $O(N)$ scaling (`< 1 s` for 100 vendors / 700 docs), **0% cross-vendor bleed** |
| **2. Priority-Budgeted 12K Context Pack** (`harness/context/pack.py`) | Protects Master + Gaps 100%; uses **65% head + 25% tail** excerpting on oversized PDFs; attaches auditable receipt & complete linked `doc_id` allow-list | Bottom PO signatures survive even on 16K-char contracts; subagent knows the closed world of its supplier and finishes in **2 calls** (`get_context_pack` → `record_facts`) |
| **3. Hybrid BM25 + Vendor-Wide 20-Day Window + Spare-Budget Fill** (`bm25.py`, `pack.py`) | Ranks emails by `3.0×(mentions invoice) + 2.0×(invoice GRN window) + 1.5×(fallback: near any delivery date, even without invoice ID) + BM25(legal vocab)`, and fills unused 12K budget before stubbing | Surfaces subtle keywordless rejections sent near delivery; never hides emails in stubs when budget is still free |
| **4. Batch `expand(doc_ids=[...])` + Deterministic Coverage Gate** (`server.py`) | Tracks `pack_stubbed` vs `expanded_docs` (persisted across checkpoints); `record_facts` & `verify_findings` **refuse** if any flagged stubbed email wasn't expanded | Enforces **both** evidence **accuracy** (verbatim citations) and evidence **completeness** (`test_coverage_and_completeness.py`) |

---

## 3. Routing Evolution: No Routing → TrueFoundry Gateway Router → Custom Finance Router

**Started with:** Fixed models (either paying frontier Opus/Sonnet everywhere or pinning a single cheap model).

**Progression measured live across every iteration:**

| Iteration | Approach | What happened live | Measured Result | Verification Log |
| :--- | :--- | :--- | :--- | :--- |
| **1. No Routing (Frontier)** | Fixed `Claude Opus 5.5` / `Sonnet 5.5` | Exact, but wildly expensive on routine orchestration & clean suppliers | `17/17` exact · **$11.52** (Opus) / **$6.60** (Sonnet) | [`runs/models-v6.jsonl`](../runs/models-v6.jsonl) |
| **2. TrueForge Auto-Routing** | Native TrueForge `0.189.0` auto mode | Reported `not_supported` in standalone `0.189.0` | Blocked | [ROUTING.md](ROUTING.md) |
| **3. TrueFoundry Gateway Router** | Virtual wording-based router (`msme-review-router`) | Saw structured legal rules on every turn → sent **24 / 24 calls to Sonnet** | **$0.82 for just 3 small cases** (**18–50× overpriced**) | [`runs/final-20261214/routing-gateway.jsonl`](../runs/final-20261214/routing-gateway.jsonl) |
| **4. Our v1 Calibrated Router** | 3-tier empirical calibration (`make calibrate`) | 100% exact (`334/334` calls on DeepSeek) — 15× cheaper than gateway, *but* didn't save on GLM or escalate on ₹ materiality | `18/18` exact · **$0.193** | [`runs/graph-router-v2.jsonl`](../runs/graph-router-v2.jsonl) |
| **5. Our v2 Finance Router** | 4 tiers (`GLM → DeepSeek → Haiku → Sonnet`) + gross-billing materiality | 100% exact, *but* over-escalated already-paid ₹90L vendors to Haiku | `hard` (600 inv): **398 s · 2,705K tok · $0.48** | [`runs/finance-router-scale.jsonl`](../runs/finance-router-scale.jsonl) |
| ![FINAL](https://img.shields.io/badge/6.%20FINAL%20v3-BEST-16A34A?style=flat-square) | **Tax-At-Risk SA 320 materiality** (suppresses ₹0 at-risk paid vendors) + **±3d statutory cliff proximity** + **Section 270A flip risk** + **Vision lock** + **closed-loop MCP refusal escalation** + **3-provider failover** | Balanced all 4 tiers & 3 providers (`63` GLM · `66` DeepSeek · `78` Haiku · `5` Sonnet on `base`+`hard`) | ![8/8 Exact](https://img.shields.io/badge/8%2F8%20Live%20Exact-2%2C131%20Inv-16A34A?style=flat-square) ![Savings](https://img.shields.io/badge/hard---47%25%20Time%20%7C%20--37.5%25%20Cost-2563EB?style=flat-square) ![Base](https://img.shields.io/badge/base-%240.026%20%2F%201K%20Inv-16A34A?style=flat-square)<br>`hard`: **212 s · $0.30** (`-50%` tokens) · `base` (1,495 inv): **116 s · $0.039** (**34% faster & 21% cheaper** than fixed DeepSeek!) | [`runs/finance-router-v2.jsonl`](../runs/finance-router-v2.jsonl), [`runs/finance-router-small.jsonl`](../runs/finance-router-small.jsonl), [`runs/router/decisions.jsonl`](../runs/router/decisions.jsonl) |

Every call still flows through **TrueForge → TrueFoundry Gateway**, preserving full session traces, approvals, and gateway cost accounting.

---

## 4. Why We Did NOT Use Daytona Code Execution for Tax Math (And Where We Still Use It)

**Considered:** Running Python tax calculations and CSV/PDF parsing inside TrueForge's **Daytona code sandbox**.

**Problems we recognized:**
1. **Unverified ad-hoc LLM scripts ≠ statutory audit:** Letting an LLM improvise Python scripts per run risks off-by-one 15d/45d bugs, wrong RBI compound monthly interest, or US `MM/DD/YYYY` date parsing.
2. **Security blast radius:** Giving a financial agent shell execution opens an unnecessary command-execution surface if a supplier embeds a prompt injection inside a PDF (`J07`, `R1`).
3. **Cold-start latency:** Booting a Daytona container adds 5–15 seconds per review and breaks air-gapped local setups.

**Final decision:**
- **Default agents (`msme-review-routed`, `msme-review`, `msme-ocr`, `msme-due-watch`):** `"sandbox": {"enabled": False}` (`agent/register.py`). 100% of statutory arithmetic runs in our audited, 801-test deterministic MCP server (`domains/msme_43bh/rules.py`), independently cross-checked against a zero-shared-code `oracle.py` across 405 differential cases and 10/10 planted-bug mutation tests.
- **Git-backed Skill variant (`msme-review-skills`):** Explicitly enables Daytona (`"sandbox": {"enabled": True, "environment_name": "trueforge-sandbox-env"}`) when `--skill-url` is passed, mounting version-controlled `skills/msme-rulebook` inside TrueForge's Daytona sandbox from the exact same rulebook source.

---

## 5. Enforced MCP Stage Machine & Dual Human Approval

Instead of hoping an agent calls tools in order or remembers to ask before paying, `harness/mcp/server.py` enforces a strict state machine, and TrueForge enforces native tool approval on both irreversible actions:

```mermaid
stateDiagram-v2
    [*] --> new
    new --> started : start_case (Ingest + Trigram Graph + 0-LLM First Pass)
    started --> started : Parallel TrueForge Subagents\nget_context_pack -> expand(doc_ids) -> record_facts\n[5-Layer Grounding + Coverage Gate]
    started --> computed : compute_review (Deterministic rules.py)
    computed --> started : New record_facts (invalidates hash)
    computed --> verified : verify_findings\n[Completeness + Full Citations + SHA-256 findings_hash]
    verified --> started : Any fact edit (wipes findings_hash)
    verified --> released : TrueForge Approval #1: release_payment_batch(hash)\nTrueForge Approval #2: file_return(hash)\n[Idempotent actions.jsonl]
    released --> [*] : Review closed (mutations blocked)
```

**Why TWO separate approvals?** In Indian corporate governance (**Segregation of Duties**), releasing bank cash (`release_payment_batch`, CFO/Treasury cash-flow decision) and filing **Form MSME-1** with MCA (`file_return`, CA/Company Secretary statutory declaration) have different owners and legal liabilities. Splitting them lets a human approve one and decline the other independently.

---

## 6. TrueForge-Native Vision OCR (`msme-ocr`)

**Problem:** Real Indian SME Udyam certificates and bills arrive as scanned image-only PDFs or phone photos (`.png`/`.jpg`) with zero selectable text.

**Final architecture (`harness/ingest/ocr.py`):** Dedicated `msme-ocr` TrueForge agent using native multimodal `FileContentPart` attachments on `google-gemini/gemini-3-5-flash`, automatic two-provider TrueForge failover to `truefoundry/claude-haiku-5-5`, 2048px image normalization, **SHA-256 disk caching** (`runs/ocr_cache/`), and `[[ILLEGIBLE]]` fail-closed safety. On `cases/scanned/S1`, `msme-ocr` transcribed the raster Udyam PDF in **10.6 s at $0.00 gateway credit** and scored **5 / 5 exact** ([`runs/finance-router-small.jsonl`](../runs/finance-router-small.jsonl)).

---

## 7. Committed GitHub Verification Logs (Reproducible by Judges)

Every benchmark number above can be inspected directly in GitHub or re-scored locally at **$0 spend**:

| Verification Log in GitHub | What It Proves | Local Replay Command |
| :--- | :--- | :--- |
| [`runs/ladder.jsonl`](../runs/ladder.jsonl) | 4-rung ablation (`0/600` bare TrueForge → `600/600` harness) | `uv run python -m harness.eval.report runs/ladder.jsonl` |
| [`runs/finance-router-small.jsonl`](../runs/finance-router-small.jsonl) & [`runs/finance-router-v2.jsonl`](../runs/finance-router-v2.jsonl) | Final v3 Finance Router (`8/8` exact, 2,131 inv, `base` $0.039, `hard` $0.30, `S1` OCR, `R1` redteam) | `uv run python -m harness.eval.report runs/finance-router-small.jsonl runs/finance-router-v2.jsonl` |
| [`runs/finance-router-scale.jsonl`](../runs/finance-router-scale.jsonl) | v2 gross-billing router baseline (`hard` 398 s / $0.48 → proves v3 `-47%` time / `-37.5%` cost drop) | `uv run python -m harness.eval.report runs/finance-router-scale.jsonl` |
| [`runs/router/decisions.jsonl`](../runs/router/decisions.jsonl) | Per-call routing decisions, SA 320 materiality, risk classes, providers & costs | Inspect directly or in Close Desk Audit Pack |
| [`runs/final-20261214/routing-gateway.jsonl`](../runs/final-20261214/routing-gateway.jsonl) & [`routing-ours.jsonl`](../runs/final-20261214/routing-ours.jsonl) | TrueFoundry wording router (24/24 Sonnet, $0.82/3 cases) vs our calibrated router | `uv run python -m harness.eval.report runs/final-20261214/routing-gateway.jsonl runs/final-20261214/routing-ours.jsonl` |
| [`runs/final-20261214/judged.jsonl`](../runs/final-20261214/judged.jsonl) & [`models.jsonl`](../runs/final-20261214/models.jsonl) | Final release: `54/54` DeepSeek `pass^3` + 6-model comparison (`18/18` each) | `uv run python -m harness.eval.report runs/final-20261214/judged.jsonl runs/final-20261214/models.jsonl` |
| [`runs/models-v6.jsonl`](../runs/models-v6.jsonl) & [`runs/guards-v10.jsonl`](../runs/guards-v10.jsonl) | Opus ($11.52) / Sonnet ($6.60) vs DeepSeek ($0.18) + MiniMax guard recovery (`3/3` exact) | `uv run python -m harness.eval.report runs/models-v6.jsonl runs/guards-v10.jsonl` |
| [`runs/final-20261214/rehearse.jsonl`](../runs/final-20261214/rehearse.jsonl) & [`runs/rehearse-v7.jsonl`](../runs/rehearse-v7.jsonl) | `22/22` unseen random judge-simulator runs exact (`0` unsafe) | `uv run python -m harness.eval.report runs/rehearse-v7.jsonl runs/final-20261214/rehearse.jsonl` |
| [`runs/final-20261214/facts/`](../runs/final-20261214/facts/) | 66 saved live fact snapshots replayed through `rules.py` + `oracle.py` | `make score` (`66/66` exact, `0` unsafe, `11 s`, `$0`) |
