# MSME Close Desk: an MSME payment investigator on TrueForge

**User:** the accounts or tax team of an Indian company closing its books. **Task:** for every supplier invoice of the
year, decide whether its deduction is allowed or disallowed under s.37(2)(g) of the Income-tax Act 2025 (formerly
s.43B(h)), which depends on paying micro and small suppliers within the MSMED Act's 15/45-day limit. The answer is
in the evidence, not the ledger: Udyam certificates, signed purchase orders and amendments, goods receipts, and
objection emails that move the acceptance date. The agent investigates that evidence in a TrueForge session,
deterministic rules compute every rupee (and the s.16 interest owed to suppliers), every figure links to its
source, and a person approves the payment batch (with the tax-audit schedule) and the Form MSME-1 filing in
TrueForge.

## Set up and run (local, tested)

```bash
git clone https://github.com/VirusHacks/true-forge-round-2 && cd true-forge-round-2
cp .env.example .env    # set TFY_API_KEY (TrueFoundry gateway) and MCP_TOKEN (any long random string)
make setup              # Python (uv) and the web app's packages
make trueforge          # terminal 1: TrueForge 0.189.0 on :8790
make mcp                # terminal 2: the harness (MCP tools + app API) on :8765
make web                # terminal 3: MSME Close Desk on :3000
make configure          # model provider, MCP connector (with the token) and the agents, in TrueForge
make demo-check         # go / no-go: services, approval gate, token auth, no-model test suites
open http://localhost:3000   # pick or upload a case, press Start review, approve in the session
```

With Docker instead (tested 12 Dec: a full G1 review inside the stack, exact):
`docker compose up -d --build`, then `docker compose run --rm setup`, then open http://localhost:3000.

## Input card

A case is one folder (or a ZIP of it): `case.yaml` (company, tax year, `as_of` date after the year end, tax rate),
`vendor_master.csv` (supplier id, name, GSTIN, Udyam number, MSME flag), `ledger.csv` (invoices, payments and
credit notes in whole rupees before GST), `grn.csv` (goods receipt date per invoice), `documents/` (text PDFs:
Udyam certificates, purchase orders, amendments, invoices) and `correspondence/` (emails as `.txt` with From, To,
Date and Subject headers). Up to 100 suppliers, 3,000 ledger rows, 400 PDFs and 600 emails. Spreadsheet edits are
fine: `₹`, Indian commas, `05/03/2027` (read day first) or `5-Mar-2027`, renamed or reordered columns.
**Samples:** [`cases/samples/G1`](cases/samples/G1) (normal), [`G2`](cases/samples/G2) (conflicting evidence: an
objection email and a PO amendment), [`G3`](cases/samples/G3) (missing and unsafe evidence). Each has its answer in
`ANSWERS.csv`. The [rubric](docs/RUBRIC.md) shows how to make a new case and work out the answer by hand.

## Test set

`make testset` runs the agent live on 15 cases with expected answers (the 3 samples and the 12 judge-style edits in
`cases/judge`) and prints the score. Larger suites: `cases/base` (50 suppliers, 1,495 invoices) and `cases/hard`
(30 suppliers, 600 invoices); see [docs/BENCHMARK.md](docs/BENCHMARK.md) and [docs/EVALUATION.md](docs/EVALUATION.md).
`make test` runs the no-model suites (rules vs an independent oracle, mutation, break-it, red-team, recovery).
`make rehearse SEED=n` builds a random normal + hard input the way the rubric tells judges to, runs it and scores it.

## Models used

All model calls go through TrueForge. Harness runs: **DeepSeek V4.1 Flash** via the TrueFoundry gateway (default),
Claude Haiku 5.5 and Claude Sonnet 5.5 (comparison), Gemini 3.5 Flash-Lite (free tier, early versions).
Baselines and trials: GLM 5.3 Flash, gpt-oss-120b, Claude Sonnet 5.5 (single-prompt). Every run's model and cost
is in `runs/*.jsonl`.

## Known limitations

- One review at a time per harness process; the two judge inputs run one after the other.
- Text PDFs only: a scanned document is held, never read. Amounts are before GST; one PAN with several GSTINs is
  not modelled. The s.16 interest is a memo with a stated method (monthly rests, 3 × the bank rate).
- The payment release, the tax-audit schedule and the MSME-1 filing go to a mock ledger (`runs/*/actions.jsonl`);
  nothing real moves or is filed.
- TrueForge 0.189.0's own auto model routing reports `not_supported` in standalone mode. TrueFoundry's gateway
  router works through it but sent every agent call to Sonnet (it routes on wording; 18–50× the cost). Our own
  router (`make router`, agent `msme-review-graph-routed`) routes on the harness's signals and calibration from our
  runs: 18 of 18 exact at fixed-DeepSeek cost ([docs/ROUTING.md](docs/ROUTING.md)). The judged agent stays on
  fixed DeepSeek V4.1 Flash, measured on 120 runs.
- The app API has no login (the MCP tools need a bearer token); TrueForge runs in its local SQLite mode.
- Synthetic data; the legal reading is ours (see docs/PROBLEM.md), not a CA's opinion.

## Declarations

Built during the build window. Reused: our Round 1 work (`VirusHacks/forge`, which also hosts the rulebook skill),
TrueForge 0.189.0, open-source libraries in `pyproject.toml` and `web/package.json`. AI coding tools: Claude Code,
Codex and Gemini (Antigravity), with every change reviewed and tested.

| Document | What it covers |
|---|---|
| [AGENTS.md](AGENTS.md) | Architecture map, invariants, guardrails, commands, and handoff guide for any coding agent |
| [docs/PRODUCT.md](docs/PRODUCT.md) | Who uses it and when: the objective, users, how often each obligation falls due, daily to yearly use, deployment |
| [docs/PROBLEM.md](docs/PROBLEM.md) | The problem, the rulebook, test cases, and why we chose it |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System boundaries, evidence graph, MCP stage machine, and deployment topology |
| [docs/ROUTING.md](docs/ROUTING.md) | Our model router: how it picks each call's model, calibration from our runs, the log, results against the gateway router |
| [docs/CONTEXT_ENGINEERING.md](docs/CONTEXT_ENGINEERING.md) | How context is built (evidence graph, packs, receipts) and what TrueForge gives vs what we add |
| [docs/HARDNESS.md](docs/HARDNESS.md) | What is easy and hard from the judges' side, and how we prove the hard set is genuinely hard |
| [docs/FAILURE_MODES.md](docs/FAILURE_MODES.md) | Break-it probes, red-team defenses, guardrails, and open risks |
| [docs/PLAN.md](docs/PLAN.md) | Build plan, phases and gates, and the rules we follow |
| [docs/RUBRIC.md](docs/RUBRIC.md) | How judges build a case and work out the answer |
| [docs/EVALUATION.md](docs/EVALUATION.md) | Benchmark results, including failures, per harness version |
| [docs/RUNS.md](docs/RUNS.md) | Every live batch: model, result and cost; the four-rung ladder |
| [docs/RUN_IT_YOURSELF.md](docs/RUN_IT_YOURSELF.md) | Step by step: start the three services, load or upload a case, approve, read the results |
| [docs/BENCHMARK.md](docs/BENCHMARK.md) | What we measure, the suites, the tiers and their gates |
| [docs/JUDGES.md](docs/JUDGES.md) | Each judging criterion, the evidence, and where to see it |
| [docs/DEMO.md](docs/DEMO.md) | The 12-minute demo runbook and likely questions |
| [CONTRIBUTING.md](CONTRIBUTING.md) | How we work: branches, commits, pull requests |

All data in this repository is synthetic.
