# MSE Liability Investigator

A TrueForge agent that investigates what a company owes its micro and small suppliers. It rebuilds each legal due date from the source documents instead of trusting the ledger. It then computes the year-end tax disallowance under s.37(2)(g) of the Income-tax Act 2025 (formerly s.43B(h)) and prepares an approval-gated payment plan.

> **Status:** in development. Setup and run commands (at most 10) will go here.

| Document | What it covers |
|---|---|
| [docs/PROBLEM.md](docs/PROBLEM.md) | The problem, the rulebook, test cases, and why we chose it |
| [docs/CONTEXT_ENGINEERING.md](docs/CONTEXT_ENGINEERING.md) | How context is built (evidence graph, packs, receipts) and what TrueForge gives vs what we add |
| [docs/HARDNESS.md](docs/HARDNESS.md) | What is easy and hard from the judges' side, and how we prove the hard set is genuinely hard |
| [docs/PLAN.md](docs/PLAN.md) | Build plan, phases and gates, and the rules we follow |
| docs/RUBRIC.md | How judges build a case and work out the answer *(coming next)* |
| [CONTRIBUTING.md](CONTRIBUTING.md) | How we work: branches, commits, pull requests |

All data in this repository is synthetic.
