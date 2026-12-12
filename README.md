# MSE Liability Investigator

A TrueForge agent built on a **domain-agnostic financial investigation harness** (`harness/`) plus an MSME domain pack (`domains/msme_43bh/`). It rebuilds each legal due date from source PDFs and emails instead of trusting the ledger, computes the year-end tax disallowance under s.37(2)(g) of the Income-tax Act 2025 (formerly s.43B(h)) with an MSMED s.16 interest memo, and gates both the Clause 22 tax-audit schedule and payment batch behind TrueForge human approval. Verified by **635 automated tests** (oracle agreement, 10-bug mutation suite, adversarial red-team trust probes, second-domain generality on Trade Finance LCs, ceiling-scale graph & pack stress tests, concurrency, and crash recovery).

## Run it

```bash
cp .env.example .env              # add TFY_API_KEY and a long random MCP_TOKEN; never commit .env
docker compose up -d --build      # TrueForge :8790, harness :8765, MSME Close Desk :3000
docker compose run --rm setup     # model provider, MCP server and the msme-review agent
open http://localhost:3000        # load a case, send "Run the year-end MSME review for this case.", approve
```

Without Docker: `make setup`, then in three terminals `make trueforge`, `make mcp` and `make web`, then
`make register`. Judges can build their own case from [docs/RUBRIC.md](docs/RUBRIC.md) and upload it as a ZIP.

| Document | What it covers |
|---|---|
| [AGENTS.md](AGENTS.md) | Architecture map, invariants, guardrails, commands, and handoff guide for any coding agent |
| [docs/PROBLEM.md](docs/PROBLEM.md) | The problem, the rulebook, test cases, and why we chose it |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System boundaries, evidence graph, MCP stage machine, and deployment topology |
| [docs/CONTEXT_ENGINEERING.md](docs/CONTEXT_ENGINEERING.md) | How context is built (evidence graph, packs, receipts) and what TrueForge gives vs what we add |
| [docs/HARDNESS.md](docs/HARDNESS.md) | What is easy and hard from the judges' side, and how we prove the hard set is genuinely hard |
| [docs/FAILURE_MODES.md](docs/FAILURE_MODES.md) | Break-it probes, red-team defenses, guardrails, and open risks |
| [docs/PLAN.md](docs/PLAN.md) | Build plan, phases and gates, and the rules we follow |
| [docs/RUBRIC.md](docs/RUBRIC.md) | How judges build a case and work out the answer |
| [docs/EVALUATION.md](docs/EVALUATION.md) | Benchmark results, including failures, per harness version |
| [CONTRIBUTING.md](CONTRIBUTING.md) | How we work: branches, commits, pull requests |

All data in this repository is synthetic.
