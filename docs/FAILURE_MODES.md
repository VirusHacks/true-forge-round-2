# Failure Modes, Guardrails & Known Limits

> **Core safety rule:** *Return the exact statutory answer, or a named hold explaining what evidence resolves it.
> Never produce a silent wrong figure, a negative total, or an uncaught crash.*
>
> Every tested row below is verified locally via `make lint && make test` and `make demo-check` (GitHub Actions billing
> is disabled on this account; suites include `tests/test_breakit.py`, `tests/test_redteam.py`, `tests/test_reworded_injection.py`,
> `tests/test_hardening.py`, `tests/test_ocr.py`, `tests/test_router.py`, `tests/test_mutation.py`,
> `tests/test_graph_engineering.py`, `tests/test_scale_and_recovery.py`, `tests/test_app_api.py`,
> `tests/test_judge_anomalies.py`, `tests/test_judge_set.py`, and `tests/test_mcp_workflow.py`).

---

## 1. Input & Spreadsheet Resilience

Real finance exports contain messy formatting, missing cells, duplicates, and Excel date quirks. Bad rows never
crash the review or corrupt unrelated invoices—only affected invoices are held with an explicit resolution code.

| Input or spreadsheet condition | Harness behavior | Hold code / Test |
|---|---|---|
| Currency symbols & Indian commas (`2,40,000`, `₹240000`, `240000.00`) | Normalized cleanly to whole INR and reported | Verified (`test_breakit.py`) |
| Alternate date formats (`10-Mar-2027`, `Mar 10, 2027`, `2027/03/10`, `10.03.27`) | Parsed day-first into ISO `YYYY-MM-DD` and reported | Verified (`test_breakit.py`) |
| US-style slash date (`3/10/2027`) landing after `as_of` in `grn.csv` or `ledger.csv` | Held instead of silently shifting due dates | `IMPLAUSIBLE_DATE` |
| Renamed/aliased headers (`Vendor ID`, `Invoice No`, `Supplier ID`, `Receipt Date`), reordered or extra columns | Matched via aliases and normalization notes reported | Verified (`test_breakit.py`) |
| Genuinely missing required column or file, or `as_of <= tax_year.end` | Stops cleanly before review, naming the exact file & field (never `KeyError`) | Fatal validation error |
| Whitespace padding, lowercase enums (`invoice`, `y`), CRLF, UTF-8 BOM | Normalized cleanly and reported | Verified (`test_breakit.py`) |
| Blank or invalid receipt date, missing GRN row | Holds only that invoice | `MISSING_ACCEPTANCE_DATE` |
| Duplicate invoice number or duplicate GRN row | Holds only the affected invoice | `DUPLICATE_INVOICE` / `DUPLICATE_RECEIPT` |
| Duplicate payment row (including Excel copy-paste rows sharing the exact same `entry_id`, same vendor + `doc_no`, or identical `(vendor, date, amount, ref)`) | Rows indexed as lists (never overwritten by dict key); checked before per-row problem filtering; affected vendor/invoice held | `DUPLICATE_PAYMENT` (`test_hardening.py`) |
| Payment or credit note referencing another known vendor's invoice | Refused from allocation; vendor held | `PAYMENT_WRONG_VENDOR` |
| Unknown supplier on an invoice | Holds only that invoice | `UNKNOWN_VENDOR` |
| Invalid or negative payment row | Holds named invoice (`PAYMENT_ROW_INVALID`) or vendor (`PAYMENT_UNPLACEABLE`) | Verified (`test_breakit.py`) |
| Payment or credit note dated after `as_of` | Ignored with warning (engine & oracle aligned) | Verified (`test_oracle_agreement.py`) |
| Credit notes exceeding their invoice amount | Held; net payable never goes negative | `CREDIT_EXCEEDS_INVOICE` |
| Two signed amendments on the same effective date | Held instead of last-one-wins | `CONFLICTING_TERMS` |
| Scanned (image-only) PDF or `.png`/`.jpg` scan | Transcribed via TrueForge Vision OCR (`msme-ocr`, SHA-256 cached) and flagged `SCANNED_DOCUMENT` for Vision-tier verification; blank/illegible/corrupt PDFs fail closed without guessing | `SCANNED_DOCUMENT` / `MISSING_CERTIFICATE` (`test_ocr.py`) |
| Renamed PDFs without `UDYAM_`/`PO_`/`AMD_` prefixes | Classified by content regex, extracted, and guarded | Verified (`test_graph_engineering.py`) |
| Shared PDF referencing multiple suppliers | Tagged `[SHARED with ...]` in context pack & audited in `graph.stats()` | Verified (`test_graph_engineering.py`) |
| Flat ZIP upload (files at ZIP root) or back-to-back uploads within 1 s | Staged via `_raw` + UUID suffix; both flat & nested ZIPs work | Verified (`test_app_api.py`) |
| Supplier with zero invoices in period | Skipped from subagent investigation (0 wasted tokens) | Verified (`test_breakit.py`) |

---

## 2. Adversarial & Model Trust Defenses

Every model shortcut observed in multi-model testing or red-teaming is blocked deterministically inside the MCP
tools (`isError` returned so the subagent corrects itself).

| Threat or model failure mode | Enforced guardrail | Verification |
|---|---|---|
| Fabricated quote or parenthesised fake label (`"(not found)"`) | `record_facts` requires verbatim substring presence on the cited page (no bypasses) | `test_redteam.py` |
| Cross-supplier citation (PDF **or** email) | Cited `documents/` and `correspondence/` must belong to this entity in the evidence graph | `test_redteam.py` |
| Forged supplier email claiming an objection, or same-sender raise + remove | Buyer-sender domain check rejects supplier-sent `cite_raised` and same-sender pairs | `test_redteam.py` |
| Dropping one of two conflicting POs, or recasting a conflicting PO as an amendment | Every PO of the vendor must be recorded; a PO PDF cannot be cited as an amendment | `test_mcp_workflow.py` |
| Recording an existing Udyam certificate as "missing" | Refused while any readable Udyam PDF (by prefix or content) exists for the vendor | `test_mcp_workflow.py` |
| Recording an agreed written email amendment as unsigned | Refused when email confirmation proves bilateral agreement | `test_mcp_workflow.py` |
| False quarantine to skip work, or ignoring a real prompt injection | Quarantine requires real injection text; conversely, detected injections **must** be quarantined (10/10 red-team phrasings caught, 0 false positives across all suites) | `test_redteam.py` |
| Unverified or stale-hash action release | Strict MCP stage machine + canonical SHA-256 `findings_hash`; any new fact invalidates the hash | `test_mcp_workflow.py` |
| Post-release mutation or duplicate payment/filing | Review closes on release; both `release_payment_batch` and `file_return` are idempotent (one ledger row each) | `test_mcp_workflow.py` |
| Direct MCP bypass without TrueForge approval | `/mcp` requires `Authorization: Bearer $MCP_TOKEN` (`HTTP 401` without it); Docker Compose keeps harness internal-only | `test_mcp_workflow.py` |
| Path traversal (`../`), ZIP bomb, or Tally / Webhook SSRF URL (`169.254.169.254`, metadata hosts, private/internal IPs or ports) | Strict containment inside active case folder; uploads capped at 50 MB / 200 MB / 2,000 files; `validate_tally_url()` blocks metadata/link-local/internal harness ports while permitting Tally `:9000`; `validate_webhook_url()` enforces public `https://` only and blocks private/loopback/metadata IPs | `test_redteam.py`, `test_app_api.py`, `test_hardening.py`, `test_ops_and_notifications.py` |
| Model arithmetic errors | Models never compute rupees or dates; all calculations run in `rules.py`, cross-checked against zero-shared-code `oracle.py` (405 differential cases + 10/10 planted-bug mutation suite) | `test_oracle_agreement.py`, `test_mutation.py` |
| Retrieval bias / missed overflow email (keywordless rejection or 30+ emails exceeding 12K pack budget) | Vendor-wide 20-day delivery-window fallback boosts keywordless near-delivery emails even without invoice IDs; unused 12K budget fills in full; deterministic Coverage Gate in `record_facts` and `verify_findings` refuses finalization until every stubbed flagged doc is read via `expand(doc_ids=[...])` | `test_coverage_and_completeness.py` |

---

## 3. Operational & Scale Resilience

| Risk | Mitigation | Verification |
|---|---|---|
| Concurrent case overwrite or double-clicked `/api/start-review` | Loading a new case returns `HTTP 409` while active; `run.starting` under `run.lock` prevents duplicate TrueForge sessions on rapid double-clicks and surfaces background turn errors on `/api/run` | `test_app_api.py`, `test_hardening.py` |
| Parallel subagent race conditions | `threading.RLock` serializes all `Run` state mutations and `trace.jsonl` appends | `test_scale_and_recovery.py` |
| Server restart mid-review | Atomic `checkpoint.json` (`os.replace`) written on every state transition; `Run.restore()` resumes with zero lost subagent facts | `test_scale_and_recovery.py` |
| Oversized entity pack dropping emails or Gaps | Priority-ordered section budgeting with 65% head / 25% tail excerpting preserves Master, top Correspondence, and Gaps | `test_scale_and_recovery.py` |
| Slow graph build at rubric ceiling (100 vendors, 700 docs) | Single-pass parallel PDF ingestion + rarest-trigram prefiltered SQLite graph (>97% regex skip, sub-second build) | `test_scale_and_recovery.py` |

---

## 4. Known Boundaries & Residual Risks

| Boundary / Risk | Impact & Handling |
|---|---|
| **Model provider throttling or outage (429/5xx)** | TrueForge retries automatically; switching to fallback `Claude Haiku 5.5` is one command (`make register MODEL=...`); the Finance-Aware Router (`harness/router`) executes **provider-diverse failover** (e.g., `zai` → `deepseek` → `anthropic`) while respecting vision requirements. |
| **Forged supplier documents** | Cryptographic document authenticity / registry verification against the live Udyam portal is out of scope; every source PDF is linked in the UI and evidence card for human review. |
| **Handwritten or degraded scans** | Printed scanned PDFs and images (`.png`/`.jpg`/`.jpeg`) are transcribed via TrueForge Vision OCR (`msme-ocr`, `cases/scanned/S1`); blank or illegible scans return `[[ILLEGIBLE]]` and fail closed to `MISSING_CERTIFICATE` rather than guessing. |
| **Multi-GSTIN suppliers under one PAN & GST-inclusive ledgers** | Out of scope by stated rubric convention ([RUBRIC.md](RUBRIC.md) §6); invoice amounts are pre-GST INR. |
| **Scale beyond 30 concurrent subagents** | Tested up to 30 parallel subagents (case limit is 100 suppliers); main-thread compaction triggers past 80K tokens. |
| **Novel prompt-injection phrasing** | Guarded in depth: broadened scanner + buyer-sender domain check + verbatim grounding + entity ownership + deterministic rules + dual human approval. |

---

## 5. Module Map of Guardrails

- **Ingestion & normalization:** `harness/ingest/normalize.py`, `harness/ingest/validate.py`, `harness/ingest/reader.py`, `domains/msme_43bh/plugin.py: anomalies()`.
- **Evidence graph & context:** `harness/graph/store.py`, `harness/context/pack.py`, `harness/plugin_api.py`.
- **Grounding & fact validation:** `harness/verify/grounding.py`, `domains/msme_43bh/extract.py`, `domains/msme_43bh/plugin.py: validate_facts()`.
- **Rules & independent verification:** `domains/msme_43bh/rules.py`, `domains/msme_43bh/oracle/oracle.py`.
- **Workflow, auth, checkpoints & uploads:** `harness/mcp/server.py`, `harness/state.py`, `harness/app_api.py`, `agent/register.py`.
