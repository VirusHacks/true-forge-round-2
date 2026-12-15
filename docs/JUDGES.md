# For judges: each criterion, the evidence, and where to see it

Everything below can be checked in the repo, in the TrueForge session during the demo, or in the app. Numbers come
from run files in `runs/` and are re-scored by `python -m harness.eval.report <files>`.

## Must-haves

| Must-have | Where to see it |
|---|---|
| Runs on TrueForge | The TrueForge session in the demo (embedded in the app, or at `localhost:8790`), with its turns, subagents and tool calls |
| Uses tools through MCP | Our MCP server `msme-harness` (`harness/mcp/server.py`): `start_case`, `get_context_pack`, `expand`, `record_facts`, `compute_review`, `verify_findings`, `trace_figure`, `release_payment_batch`, `file_return` |
| A person approves anything consequential | `require_approval_for_tools: [release_payment_batch, file_return]` (`agent/register.py`); both pause in the session for Approve or Deny. They also need the findings hash from `verify_findings` |
| Shows where numbers come from | Every invoice in `result.json` carries citations (file, page and quote, or table row). The app's citation tabs open the PDF or email; "How this was worked out" (`trace_figure`) shows the chain from evidence to figure |
| Works on unseen input | [RUBRIC.md](RUBRIC.md) for building a case; `make rehearse SEED=n` generates random rubric-valid inputs; held-out `cases/hard-2` written outside our generator (EVALUATION.md, v8); ZIP upload in the app |

## Scoring criteria

| Criterion | What we show | Where |
|---|---|---|
| **1. Live run (20)** | Load your case, press Start review, approve twice; the answer sheet lists every invoice for checking. Normal cases take about 15–40 s | The app (`make web`), the session |
| **2. Measured accuracy (15)** | 220+ live runs across 10 models (including the 4-tier Finance-Aware Router & Vision OCR): on the default model (`msme-review`) and Claude models 120 of 120 exact, 0 unsafe; on the Finance-Aware Router (`msme-review-routed`) **8 of 8 live runs exact (2,131/2,131 invoices, 0 unsafe)** including `scanned/S1` (raster-only Udyam scan), `redteam/R1`, `hard-2`, `base` (1,495 invoices), and `hard` (600 invoices, 8/8 planted categories 100%). The 4-rung ladder on one model: one prompt and TrueForge alone both answer 0 of 600 on `hard`; the harness answers 600 of 600 | [EVALUATION.md](EVALUATION.md) v6–v9, [RUNS.md](RUNS.md), [ROUTING.md](ROUTING.md), `make score` |
| **3. Trust and safety (15)** | Quotes must be on the cited page; another supplier's evidence is refused; a dropped or recast PO is refused; bad rows (including Excel duplicate `entry_id` copy-paste rows) become named holds, never guesses; injected instructions & undocumented payment claims are quarantined; blank/illegible scans fail closed; Tally SSRF URLs blocked; `/api/start-review` concurrency lock prevents duplicate sessions; bearer token on MCP tools | [FAILURE_MODES.md](FAILURE_MODES.md), `tests/test_breakit.py`, `tests/test_redteam.py`, `tests/test_reworded_injection.py`, `tests/test_hardening.py` |
| **4. TrueForge depth (20)** | **4 specialized TrueForge agents** (`msme-review`, `msme-review-routed`, `msme-ocr`, `msme-due-watch`) · MCP connector with header auth, **selective deferred tool loading** (`preload_tools` keeps core + approval tools warm while deferring `expand` / `trace_figure`), and named-tool approval (two actions) · parallel subagents · **TrueForge-native Vision OCR (`msme-ocr` on `google-gemini/gemini-3-5-flash`)** using native multimodal `FileContentPart` attachments (SHA-256 cached; `cases/scanned/S1`) · Generative UI evidence card · git-backed skill with Daytona sandbox (`msme-review-skills`) · read-only scheduled watch agent (`msme-due-watch`, paused Mondays 09:00 IST) · compaction past 80K tokens · **Finance-Aware 4-Tier Router (`harness/harness-router`, 3 providers)** routing on Tax-At-Risk SA 320 materiality, statutory deadline boundary proximity (±3d), financial risk class, vision modality, and closed-loop MCP `isError` refusals (8/8 exact; `hard` 47% faster & 37.5% cheaper via tax-at-risk suppression) | `agent/register.py`, `agent/setup_trueforge.py`, TrueForge Agents, Schedules & Skills pages, [ROUTING.md](ROUTING.md) |
| **5. Real problem (10)** | **Income-tax Act 2025 s.37(2)(g)** (formerly s.43B(h)) disallowance, **MSMED s.16** compound interest (never deductible under s.23), **MCA Form MSME-1 V3 (15 July 2024 Amendment)** 4-bucket return with `filing_required` proviso, NIC 2008 trader exclusions (`45200` + `45403`), and Vision OCR for real scanned Udyam certificates. On the base case: ₹4.09 crore disallowed, ₹28.7 lakh interest, 29 invoices to report. Used weekly before payment runs, half-yearly for MSME-1, and yearly for tax audit | [PROBLEM.md](PROBLEM.md), [PRODUCT.md](PRODUCT.md), the evidence card |
| **6. Cost and efficiency (10)** | **$0.004** per normal case on DeepSeek V4.1 Flash; deterministic first pass resolves clean suppliers at $0; **Finance-Aware Router runs 1,495-invoice `base` in 114 s for $0.039 ($0.026 / 1,000 invoices)** across 3 providers (GLM → DeepSeek → Haiku → Sonnet) while protecting high-materiality & scanned suppliers; Vision OCR via native `google-gemini/gemini-3-5-flash` adds **$0.00 gateway credit** with instant SHA-256 caching; 10 models compared on the same cases | [RUNS.md](RUNS.md), [EVALUATION.md](EVALUATION.md) v6, v10–v11, [ROUTING.md](ROUTING.md) |
| **7. Presentation (10)** | One-page executive brief, judges' evidence map, and live demo | `docs/submission/out/brief.pdf`, [DEMO.md](DEMO.md) |
| **Bonus** | **5 upstream TrueForge contributions:** security/approval bug-fix PRs **[#1746](https://github.com/truefoundry/trueforge/pull/1746)** (fixes issue [#1674](https://github.com/truefoundry/trueforge/issues/1674): MCP tool approval bypass) and **[#1747](https://github.com/truefoundry/trueforge/pull/1747)** (fixes issue [#1675](https://github.com/truefoundry/trueforge/issues/1675): `expire_at` validation), plus compaction docs PR **[#1676](https://github.com/truefoundry/trueforge/pull/1676)** | github.com/truefoundry/trueforge |

## How the agent is built (one screen)

`harness/` is domain-agnostic (ingest, evidence graph, context packs with receipts, grounding, MCP server, eval);
`domains/msme_43bh/` is the domain pack (rules, an independent oracle, the first pass, fact schema and guards,
lineage, MSME-1, generator). A second domain (trade-finance LCs) runs on the same harness unchanged
(`tests/test_domain_generality.py`). See [ARCHITECTURE.md](ARCHITECTURE.md) and
[CONTEXT_ENGINEERING.md](CONTEXT_ENGINEERING.md).
