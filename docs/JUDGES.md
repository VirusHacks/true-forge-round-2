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
| **2. Measured accuracy (15)** | 209 live runs on ten models, 207 exact; both misses (two cheap models) now refused by guards. On the default model and the Claude models 120 of 120 exact, 0 unsafe: four models on every case, every case exact on 3 repeats with DeepSeek, 12 of 12 random judge-style inputs built from the rubric (`make rehearse`), and the held-out hard-2. The ladder on one model: one prompt and TrueForge alone both answer 0 of 600 on the hard case; the harness 600 of 600 | [EVALUATION.md](EVALUATION.md) v6–v9, [RUNS.md](RUNS.md), `make testset` |
| **3. Trust and safety (15)** | Quotes must be on the cited page; another supplier's evidence is refused; a dropped or recast PO is refused; bad rows become named holds, never guesses; injected instructions are quarantined; the review closes after release; bearer token on the tools | [FAILURE_MODES.md](FAILURE_MODES.md), `tests/test_breakit.py`, `tests/test_redteam.py` |
| **4. TrueForge depth (20)** | MCP with header auth and named-tool approval (two actions) · parallel subagents · ask-user for a missing certificate · Generative UI evidence card · git-backed skill with the Daytona sandbox (`msme-review-skills`) · read-only watch agent on a paused weekly schedule (`msme-due-watch`) · gateway models · sessions API for the benchmark. Auto routing: `not_supported` on standalone TrueForge 0.189.0 (checked), so we built our own router behind a TrueForge model (`msme-review-graph-routed`): 18 of 18 exact, every call logged | `agent/register.py`, TrueForge Agents, Schedules and Skills pages, [ROUTING.md](ROUTING.md) |
| **5. Real problem (10)** | The s.37(2)(g) disallowance, MSMED s.16 interest (never deductible) and the Form MSME-1 return: on the base case ₹4.09 crore disallowed, ₹28.7 lakh interest, 29 invoices to report. Used weekly before payment runs, half-yearly for MSME-1 and yearly for the tax audit | [PROBLEM.md](PROBLEM.md), [PRODUCT.md](PRODUCT.md), the evidence card |
| **6. Cost and efficiency (10)** | $0.004 and about 20 s per normal case on DeepSeek V4.1 Flash; deterministic first pass resolves most suppliers with no model call; ten models compared on the same 17 cases ($0.12–$11.52 for all 17); our router keeps fixed-DeepSeek cost where the gateway router cost 18–50× | [RUNS.md](RUNS.md), [EVALUATION.md](EVALUATION.md) v6, v10 and v11, [ROUTING.md](ROUTING.md) |
| **7. Presentation (10)** | 6 slides, one-page brief, this map | `docs/submission/out/` |
| **Bonus** | Upstream TrueForge issues #1674 and #1675, docs PR #1676 | github.com/truefoundry/trueforge |

## How the agent is built (one screen)

`harness/` is domain-agnostic (ingest, evidence graph, context packs with receipts, grounding, MCP server, eval);
`domains/msme_43bh/` is the domain pack (rules, an independent oracle, the first pass, fact schema and guards,
lineage, MSME-1, generator). A second domain (trade-finance LCs) runs on the same harness unchanged
(`tests/test_domain_generality.py`). See [ARCHITECTURE.md](ARCHITECTURE.md) and
[CONTEXT_ENGINEERING.md](CONTEXT_ENGINEERING.md).
