# AGENTS.md — Repository Context & Engineering Handoff

> Read this file first when resuming work in any coding harness or agent session.
> It is the single source of truth for repository layout, invariants, guardrails, commands, and pre-freeze deliverables.

## 1. Mission & Competition Context

- **Event:** TrueFoundry Forge-a-thon Finale (IIT Bombay).
- **Code freeze:** **16 Dec 2026, 11:00 AM IST**.
- **Runtime:** Open-source **TrueForge v0.189.0** (`@truefoundry/trueforge@0.189.0`) + our domain-agnostic Python MCP harness (`harness/`) + MSME domain pack (`domains/msme_43bh/`) + Next.js **MSME Close Desk** (`web/`).
- **Problem:** Indian company year-end MSME supplier-liability investigation under **MSMED Act s.2(b) / s.15 / s.16 / s.23** and **Income-tax Act 2025 s.37(2)(g)** (formerly s.43B(h)). Evidence is spread across Udyam certificates, signed POs/amendments, goods receipts (`grn.csv`), ledgers (`ledger.csv`), and buyer/supplier objection emails (`correspondence/`).
- **Core design thesis:** *The LLM investigates documents and records verbatim-grounded facts; the deterministic rule engine computes every rupee and due date; TrueForge enforces human approval before releasing the Clause 22 tax-audit schedule and payment batch.*

---

## 2. Non-Negotiable Invariants

1. **Never read or commit `.env` or secrets.** All data in this repository is synthetic.
2. **Never push to remote or run paid live model sessions unless explicitly asked by the user.**
3. **Keep `harness/` 100% domain-agnostic.** Zero MSME strings, tax laws, or `msme_43bh` imports inside `harness/`. Domain specifics belong in `domains/msme_43bh/` and `domain.yaml`.
4. **Keep `domains/msme_43bh/rules.py` and `domains/msme_43bh/oracle/oracle.py` strictly independent.** Zero shared helper functions or imports between them. Every rule change must be implemented independently in both and verified by `tests/test_oracle_agreement.py` and `tests/test_mutation.py`.
5. **Never produce a silent wrong figure, negative total, or uncaught crash.** Every data problem or evidence conflict becomes a named hold with a resolution action.
6. **Follow [CONTRIBUTING.md](CONTRIBUTING.md):** branch from `main` or active feature branch (`feat/harness-architecture-v5`, stacked on `feat/prod-hardening-v4`), atomic Conventional Commits (`feat(...)`, `fix(...)`, `perf(...)`, `docs(...)`, `test(...)`), and pass `uv run ruff check .` + `uv run pytest -q` (currently **635 tests**) before every commit.

---

## 3. Repository Map

| Path | Responsibility |
|---|---|
| `harness/plugin_api.py` | Formal `DomainPlugin` Protocol, `validate_domain_spec`, `validate_plugin`, and domain-agnostic result/record/batch adapters |
| `harness/state.py` | Atomic `checkpoint.json` persistence (`os.replace`) and mid-review crash recovery (`Run.restore`) |
| `harness/ingest/` | Single-pass `ingest_case()` with parallel PDF extraction, lazy O(1) `CaseData.index()`, tolerant CSV normalization (`normalize.py`), column aliasing & validation (`validate.py`) |
| `harness/graph/store.py` | Rarest-trigram prefiltered SQLite evidence graph (>97% regex skip, 100% lossless), batched inserts, `links(doc_id)` index, `entities_for_doc()`, memoized `shared_docs()`, `link_reasons()`, `stats()` |
| `harness/context/pack.py` | O(entity) indexed lookups, BM25 + priority-ordered section budget allocation with head+tail excerpting, content-based PDF classification, `[SHARED with ...]` warnings, auditable context receipts |
| `harness/verify/grounding.py` | Strict verbatim substring quote verification (no bypasses), canonical findings SHA-256 hash |
| `harness/mcp/server.py` | Thread-safe (`RLock`) FastMCP server (`/mcp`, Bearer `$MCP_TOKEN`), stage machine, atomic checkpointing, `restore_run`, `timings_ms`, review close on release |
| `harness/app_api.py` | Domain-agnostic REST API (`GET /api/health`, `/api/cases`, flat & nested ZIP upload, `/api/run`, `/api/doc`, `/api/start-review`) |
| `harness/fintools/money.py` | Exact rupee arithmetic (`Decimal`, half-up) and MSMED s.16 monthly-compounded interest memo |
| `harness/eval/` | Headless benchmark runner (`runner.py`), no-AI floor (`first_pass.py`), single-prompt L0 baseline (`single_prompt.py`), gateway spend tracker (`spend.py`) |
| `domains/msme_43bh/domain.yaml` | Declarative schema: CSV columns + spreadsheet aliases, `content_pattern` PDF classifiers, pack budgets |
| `domains/msme_43bh/rules.py` | Deterministic MSMED s.15 + IT Act 2025 s.37(2)(g) rule engine |
| `domains/msme_43bh/oracle/oracle.py` | Independent zero-shared-code reference oracle for scoring & mutation testing |
| `domains/msme_43bh/extract.py` | Deterministic regex first pass, content-based `doc_kind()`, broadened `INJECTION` quarantine scanner |
| `domains/msme_43bh/adapter.py` | Bridges normalized case rows + recorded facts to `rules.py` (`Payment.id` keyed by unique `entry_id`, real injection snippet citations) |
| `domains/msme_43bh/plugin.py` | Domain plugin: row/ledger anomaly holds (`IMPLAUSIBLE_DATE`, `DUPLICATE_PAYMENT`, `PAYMENT_WRONG_VENDOR`, `CREDIT_EXCEEDS_INVOICE`), fact validation (document + email ownership, buyer-sender objection check, PO completeness, certificate & quarantine guards), `action_batch()` with Clause 22 schedule |
| `domains/msme_43bh/generator/` | Synthetic case generator (PDFs, ledger, GRN, emails, hard layouts, decoys, judge cases `J01–J12`) |
| `agent/instructions.md` | Orchestration prompt for `msme-review` (the main thread only; TrueForge subagents receive the pack, which ends with the evidence rules from `skills/msme-rulebook/SKILL.md`) |
| `agent/watch_instructions.md` | Read-only unattended prompt for `msme-due-watch` (TrueForge cron / scheduled trigger) |
| `agent/register.py` | Registers MCP server + `msme-review`, optional `msme-review-skills` (git skill + Daytona), `--with-watch` (`msme-due-watch` with `@read-only`), and `--deferred` (`preload: false`, `preload_tools`) |
| `agent/demo_check.py` | Pre-demo go/no-go check (services, auth, and full deterministic + red-team + mutation test gate) |
| `skills/msme-rulebook/` | Git-backed TrueForge skill (`VirusHacks/forge`, branch `skill/msme-rulebook`) |
| `web/` | Next.js **MSME Close Desk**: case shelf, ZIP upload, embedded TrueForge iframe, live register sheet with page citations |
| `cases/` | `samples/G1–G3`, `base` (50 vendors, 1,495 invoices), `hard` (30 vendors, 600 invoices), `judge/J01–J12`, `templates/` |
| `docs/` | Consolidated docs: [PROBLEM.md](docs/PROBLEM.md), [PLAN.md](docs/PLAN.md), [ARCHITECTURE.md](docs/ARCHITECTURE.md), [RUBRIC.md](docs/RUBRIC.md), [CONTEXT_ENGINEERING.md](docs/CONTEXT_ENGINEERING.md), [HARDNESS.md](docs/HARDNESS.md), [FAILURE_MODES.md](docs/FAILURE_MODES.md), [EVALUATION.md](docs/EVALUATION.md) |

---

## 4. Test Suites & Verification Gates

Run `uv run ruff check .` and `uv run pytest -q` after every change.

| Suite | What it proves |
|---|---|
| `tests/test_oracle_agreement.py` | 400+ randomized + edge-case agreement tests between `rules.py` and independent `oracle.py` |
| `tests/test_mutation.py` | 10 planted rule bugs caught 10/10 by the independent oracle (proves oracle independence & coverage) |
| `tests/test_breakit.py` | 40+ judge & spreadsheet mutation probes (US dates, aliases, flat/bad columns, duplicate payments, wrong-vendor refs, post-`as_of` CNs, renamed PDFs, credit > invoice, etc.) |
| `tests/test_redteam.py` | 17 adversarial trust probes (parenthesis grounding bypass closed, cross-supplier PDF/email blocked, forged supplier objection blocked, same-sender raised+removed blocked, 10 injection phrasings caught with 0 false positives, path traversal blocked) |
| `tests/test_domain_generality.py` | End-to-end Trade Finance LC Discrepancy domain on `harness/` with zero harness edits + zero-MSME-leak assertion |
| `tests/test_scale_and_recovery.py` | Full-ceiling scale test (100 vendors, 2,000 invoices, 700 docs), oversized-pack preservation, concurrent subagent thread safety, crash recovery from `checkpoint.json`, and `/api/health` telemetry |
| `tests/test_graph_engineering.py` | Content-based PDF classification, multi-entity `[SHARED with ...]` tagging, auditable `link_reasons()`, and 100% lossless brute-force equivalence proof for trigram prefiltering |
| `tests/test_app_api.py` | Flat ZIP upload, back-to-back upload collision safety, normalized invoice counting |
| `tests/test_judge_set.py` | End-to-end in-process MCP workflow on `J01–J12` judge cases |
| `tests/test_agent_spec.py` | TrueForge agent spec validation (`msme-review`, `--with-watch`, `--deferred`) |
| `tests/test_docs_links.py` | Every local relative link in `README.md` and `AGENTS.md` resolves to an existing file |
| `tests/test_mcp_workflow.py` | Stage machine, findings hash invalidation, idempotent release, closed review after release, Bearer auth |

---

## 5. Key Commands

```bash
# Quality gates (no network, no model spend)
make lint                              # uv run ruff check .
make test                              # uv run pytest
make demo-check                        # pre-demo services + full security/correctness gate

# Local services (3 terminals, or use `make up` for Docker Compose)
make trueforge                         # TrueForge v0.189.0 on :8790
make mcp                               # Harness MCP + App API on :8765 (reads MCP_TOKEN from .env)
make web                               # MSME Close Desk on :3000

# Register TrueForge agents
make register                          # msme-review (default model)
uv run python -m agent.register --with-watch --deferred   # + msme-due-watch & deferred tool loading

# Deterministic baselines (no model spend)
uv run python -m harness.eval.first_pass cases/hard/case cases/hard/card.yaml
uv run python -m harness.eval.spend    # inspect gateway token/USD spend across runs/*.jsonl
```

---

## 6. Remaining Pre-Freeze Checklist (Before 16 Dec 2026, 11:00 IST)

1. **Merge & PR:** Review `feat/prod-hardening-v4` and `feat/harness-architecture-v5` commits, push, and open stacked PRs (or one PR from `feat/harness-architecture-v5`) into `feat/harness-v1` / `main`.
2. **Live TrueForge Re-Registration:** Register updated `msme-review` (plus `--with-watch` for `msme-due-watch`, and benchmark `--deferred` token savings).
3. **Repeatability & Multi-Model Evaluation (paid runs — user-triggered):**
   - Run `n = 3` on `G1`, `G2`, `G3`, `J01–J12`, `base`, and `hard` on harness v4; record raw JSONL in `runs/` and update [docs/EVALUATION.md](docs/EVALUATION.md).
   - Run 3-model comparison table (e.g. DeepSeek V4.1 Flash, Claude Haiku 5.5, GLM 5.3 Flash) on `G2` + `hard` with accuracy, latency, tokens, and USD cost.
   - Build a small held-out `cases/hard-2/` (5–8 vendors with fresh human-written email phrasing) and benchmark once to prove zero generator-overfitting.
4. **Judge Deliverables & Rehearsals:**
   - Write `docs/JUDGES.md` (6-minute judge quickstart + copy-paste rubric edits).
   - Export 1-page PDF brief and <= 6-slide PDF deck backed by verified `runs/*.jsonl` metrics.
   - Run 3 blind judge rehearsals (timer on, random spreadsheet + email edits) and record 1 clean backup video.
   - Tag final commit `finale` before 11:00 AM IST on 16 Dec 2026.
