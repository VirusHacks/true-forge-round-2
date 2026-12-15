# AGENTS.md — Repository Context & Engineering Handoff

> Read this file first when resuming work in any coding harness or agent session.
> It is the single source of truth for repository layout, invariants, guardrails, commands, and pre-freeze deliverables.

## 1. Mission & Competition Context

- **Event:** TrueFoundry Forge-a-thon Finale (IIT Bombay).
- **Code freeze:** **17 Dec 2026, 11:00 AM IST** (extended by one day from 16 Dec).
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
6. **Follow [CONTRIBUTING.md](CONTRIBUTING.md):** branch from `main`, atomic Conventional Commits (`feat(...)`, `fix(...)`, `perf(...)`, `docs(...)`, `test(...)`), and pass `uv run ruff check .` + `uv run pytest -q` (currently **801 tests**) before every commit.

---

## 3. Repository Map

| Path | Responsibility |
|---|---|
| `harness/plugin_api.py` | Formal `DomainPlugin` Protocol, `validate_domain_spec`, `validate_plugin`, and domain-agnostic result/record/batch adapters |
| `harness/state.py` | Atomic `checkpoint.json` persistence (`os.replace`) and mid-review crash recovery (`Run.restore`) |
| `harness/ingest/` | Single-pass `ingest_case()` with parallel PDF extraction, TrueForge-native Vision OCR (`ocr.py`, `msme-ocr` + inline fallback, SHA-256 cache, 2048px normalization), lazy O(1) `CaseData.index()`, tolerant CSV normalization (`normalize.py`), column aliasing & validation (`validate.py`) |
| `harness/graph/store.py` | Rarest-trigram prefiltered SQLite evidence graph (>97% regex skip, 100% lossless), batched inserts, `links(doc_id)` index, `entities_for_doc()`, memoized `shared_docs()`, `link_reasons()`, `stats()` |
| `harness/context/pack.py` | O(entity) indexed lookups, BM25 + vendor-wide 20-day delivery-window fallback + priority-ordered section budget allocation (full spare-budget fill, head+tail excerpting), content-based PDF classification, `[SHARED with ...]` warnings, auditable context receipts |
| `harness/verify/grounding.py` | Strict verbatim substring quote verification (no bypasses), canonical findings SHA-256 hash |
| `harness/mcp/server.py` | Thread-safe (`RLock`) FastMCP server (`/mcp`, Bearer `$MCP_TOKEN`), stage machine, atomic checkpointing, `restore_run`, `timings_ms`, review close on release |
| `harness/app_api.py` | Domain-agnostic REST API (`GET /api/health`, `/api/cases`, flat & nested ZIP upload, `/api/run`, `/api/doc`, `/api/start-review`) |
| `harness/fintools/money.py` | Exact rupee arithmetic (`Decimal`, half-up) and MSMED s.16 monthly-compounded interest memo |
| `harness/router/` | Finance-Aware 4-tier model router (`glm-5-3-flash` → `deepseek-v4-1-flash` → `claude-haiku-5-5` → `claude-sonnet-5-5`): SA 320 monetary materiality, financial risk classes, vision modality lock, closed-loop MCP refusal escalation, soft budget cap, and provider-diverse `429/5xx` failover; calibrated by `make calibrate`; documented in `docs/ROUTING.md` |
| `harness/auth.py` | Optional Neon Postgres sign-in (`cd_users`, `cd_sessions`, `cd_owners`) and per-firm ownership gate (falls back cleanly to local no-login mode when `DATABASE_URL` is unset) |
| `harness/workspace/` | Year-round client workspaces: store (living case per client, ingest log, overrides), email intake, read-only Tally XML client, daily check, day-to-day ops (`ops.py`: 1-click Mark Paid, Add/Scan Invoice via Vision OCR, 12-month FY tracker, Neon/local `cd_notifications`), Resend/SMTP + SSRF-safe webhook mailer, IMAP mailbox, `daemon` loop, REST routes `/api/clients/*` & `/api/notifications`; domain part in `domains/msme_43bh/workspace.py`; explained in `docs/CLIENTS.md` |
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
| `agent/register.py` | Registers MCP server + 4 TrueForge agents (`msme-review` with selective deferred tool loading via `APPROVAL_PRELOAD_TOOLS`, `msme-review-routed` on `harness/harness-router`, `msme-ocr` native Vision OCR, and read-only scheduled `msme-due-watch`) plus optional `msme-review-skills` (git skill + Daytona) |
| `agent/demo_check.py` | Pre-demo go/no-go check (services, auth, and full deterministic + red-team + mutation test gate) |
| `skills/msme-rulebook/` | Git-backed TrueForge skill (`VirusHacks/forge`, branch `skill/msme-rulebook`) |
| `web/` | Next.js **MSME Close Desk**: Home, New review (ZIP dropzone + 4-card guide, Finance Router selector, live 5-stage tracker + TrueForge session drawer), Results (`Summary`, `Suppliers`, `Action list`, `Audit pack` with Form MSME-1 V3 4-bucket bar, `Agent trail` with router table), Clients (1-click Mark Paid, Vision OCR bill scan, 12-month FY tracker, Tally/alerts), global Alerts bell drawer, and 3rd-party guidance (`driver.js` spotlight tours, Radix `?` toggletips, `lucide-react`, `sonner`) |
| `cases/` | `samples/G1–G3`, `base` (50 vendors, 1,495 invoices), `hard` (30 vendors, 600 invoices), `hard-2` (held-out, 9 vendors, written outside the generator), `judge/J01–J12`, `redteam/R1` (reworded CFO cash injection), `scanned/S1` (raster-only Udyam scan for Vision OCR), `templates/` |
| `docs/` | Consolidated docs: [PROBLEM.md](docs/PROBLEM.md), [ARCHITECTURE.md](docs/ARCHITECTURE.md), [RUBRIC.md](docs/RUBRIC.md), [CONTEXT_ENGINEERING.md](docs/CONTEXT_ENGINEERING.md), [HARDNESS.md](docs/HARDNESS.md), [FAILURE_MODES.md](docs/FAILURE_MODES.md), [EVALUATION.md](docs/EVALUATION.md), [RUNS.md](docs/RUNS.md) (every live batch, model and cost), [PRODUCT.md](docs/PRODUCT.md) (users, cadence, deployment), [ROUTING.md](docs/ROUTING.md) (our model router) |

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
| `tests/test_triage.py` | Fail-safe triage on held-out `hard-2`: every wrong answer belongs to a supplier sent to the model; routine mail not flagged; sender judged by domain |
| `tests/test_judge_set.py` | End-to-end in-process MCP workflow on `J01–J12` judge cases |
| `tests/test_agent_spec.py` | TrueForge agent spec validation (`msme-review`, `--with-watch`, `--deferred`) |
| `tests/test_docs_links.py` | Every local relative link in `README.md` and `AGENTS.md` resolves to an existing file |
| `tests/test_ocr.py` | TrueForge-native Vision OCR (`msme-ocr` multimodal `FileContentPart`), SHA-256 caching, `[[ILLEGIBLE]]` fail-closed, 2-provider TrueForge failover, 2048px normalization, `.png` uploads, and Vision tier routing |
| `tests/test_hardening.py` | Excel copy-paste duplicate `entry_id` protection, MCA Form MSME-1 V3 4-bucket return, NIC `45403` parity, Tally SSRF guard (IPv4-mapped IPv6 + HTTP 302 redirect blocking), `/api/start-review` SSE stream & 409 lock, CSV formula-injection guard, `X-Content-Type-Options: nosniff` |
| `tests/test_ops_and_notifications.py` | Day-to-day invoice ops (1-click Mark Paid, manual add, Vision OCR scan pre-fill), 12-month FY tracker + Form MSME-1 H1/H2, escalation alerts (`ack`/`snooze`/wakeup/auto-resolve), Resend API & webhook SSRF guard, REST endpoints |
| `tests/test_auth.py` | Optional Neon Postgres firm sign-in, cookie sessions, and cross-firm ownership isolation |
| `tests/test_mcp_workflow.py` | Stage machine, findings hash invalidation, idempotent release, closed review after release, Bearer auth |

---

## 5. Key Commands

```bash
# Quality gates (no network, no model spend)
make lint                              # uv run ruff check .
make test                              # uv run pytest
make demo-check                        # pre-demo services + full security/correctness gate

# Local services (4 terminals, or use `make up` for Docker Compose)
make trueforge                         # TrueForge v0.189.0 on :8790
make mcp                               # Harness MCP + App API on :8765 (reads MCP_TOKEN from .env)
make router                            # Finance-Aware 4-Tier Router on :8780
make web                               # MSME Close Desk on :3000 (or make web-prod)
make watch                             # year-round loop: mailbox, Tally sync, daily check, emails
make demo-client FILL=1                # a demo client dated around today (then: make fake-tally)

# Register TrueForge agents
make register                          # msme-review (default model)
uv run python -m agent.register --with-watch --deferred   # + msme-due-watch & deferred tool loading

# Deterministic baselines (no model spend)
uv run python -m harness.eval.first_pass cases/hard/case cases/hard/card.yaml
uv run python -m harness.eval.spend    # inspect gateway token/USD spend across runs/*.jsonl
```

---

## 6. Remaining Pre-Freeze Checklist (Before 17 Dec 2026, 11:00 IST)

Done (13 Dec): v6 upgrades (evidence rules in every pack, typed `record_facts`, `isError`, lineage graph and
`trace_figure`), Form MSME-1 as a second approval-gated action (`file_return`), judge simulator (`make rehearse`),
compaction on the main thread, paused watch schedule, Docker tested end to end, brief and slides built from the runs
(`docs/submission/build.py`), [JUDGES.md](docs/JUDGES.md) and [DEMO.md](docs/DEMO.md). Live, final release (14–15 Dec): the judged agent 54 of 54 exact, 0 unsafe; 189 runs on seven models, 187 exact (docs/RUNS.md)
(v6: four models on every case; v7: 12 random judge inputs). Auto model routing is `not_supported` on standalone TrueForge.

Open:
1. **Publish (the user decides):** make `VirusHacks/true-forge-round-2` public (the brief requires a public repo)
   and push an annotated `finale` tag on the frozen commit before 11:00 IST on 17 Dec.
2. **Rehearse the slot** three times with [DEMO.md](docs/DEMO.md) (`make rehearse SEED=n` for fresh inputs) and
   record one backup video from the frozen build.
3. **Held-out `hard-2`:** built and verified without a model (EVALUATION.md, v8; it found a triage gap, now fixed).
   Live on DeepSeek: 12 of 12 exact ($0.03). Still open: blind labels from a teammate for ~30 planted items.
4. **Upstream bonus:** issues #1674 and #1675 and docs PR #1676 await maintainers; ask the user before posting.
