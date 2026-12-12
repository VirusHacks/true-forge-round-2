# Build plan

> What we build, in what order, how we know each step is done, and the rules we follow so we don't repeat Round 1.
> The problem itself is in [PROBLEM.md](PROBLEM.md). This file is about **execution**.

---

## 1. What we are building, in one picture

```
 judge edits input card ──▶ generator ──▶ base case + their change
 (YAML, ~2 min)            (seeded)       PDFs · ledger CSV · emails
                                                   │
                         ┌─────────────────────────▼─────────────────────────┐
                         │                TrueForge session                   │
                         │                                                    │
                         │  root agent (+ MSME rulebook skill)                │
                         │    ├─ archive / ledger tools  (our MCP server)     │
                         │    ├─ subagents: one per vendor, extract evidence  │
                         │    ├─ engine tools: due dates, allocation,         │
                         │    │   disallowance  (deterministic Python)        │
                         │    ├─ verify_findings: checks every citation       │
                         │    ├─ ask-user: holds and missing documents        │
                         │    └─ approve ▶ release_payment_batch (gated)      │
                         └─────────────────────────┬─────────────────────────┘
                                                   ▼
                     report: dues schedule · disallowance · holds · payment plan
                     every figure cited (file · page · row)

 scorer ◀── same engine, run directly on the input card = the expected answer
```

**The key ideas that keep us honest:**
- A deterministic **engine** turns facts into rupees. The agent calls it as a tool; the model never does the arithmetic.
- A **separate reference oracle** (`eval/oracle.py`, small, sharing **no code** with `engine/`) computes the expected answer directly from the case's source data. The scorer compares the agent's output with the oracle. Engine and oracle must agree on every test case and on the hand-worked golden cases; if they disagree, one of them has a bug. Using the engine as its own judge would hide rule bugs.
- The agent's job is to get the **facts** right from documents, so accuracy measures fact-finding, which is what we want to measure.

---

## 2. Rules from Round 1 (non-negotiable)

| # | What went wrong in Round 1 | Rule for Round 2 | How we enforce it |
|---|---|---|---|
| 1 | Our best idea (graph mode) was built in the **last 6 hours** and made the default **after** the deadline | **Build the thin end-to-end slice first.** Depth comes after the whole path works | Phase 3 is a 3-vendor slice running end to end on TrueForge before any investigation depth |
| 2 | Measured late, with **n = 2** runs per configuration | **Build the scorer before the agent. Measure every day, n ≥ 5** | Phase 2 delivers the scorer; `make bench` runs nightly from Phase 3 |
| 3 | Features were configured but **not visibly firing**: compaction never fired, subagents and Code Mode were off, the cancel clip came from an older run | **If a feature doesn't fire in a real session, we don't claim it** | `docs/JUDGES.md` links each claimed feature to the session and turn where it fired |
| 4 | Free-tier models (429s, 503s) cost days and warped the design | **One reliable paid model through the TrueFoundry gateway**, chosen early, budget tracked | Phase 0 bake-off; `eval/costs.md` updated after every benchmark run |
| 5 | **Overbuilt**: Cline UI port, RepoMap dependency, 5 video cuts | **Stock TrueForge UI. No heavy dependencies. One backup recording** | The "won't build" list (section 6); every new dependency is agreed by the team first |
| 6 | Approval in the demo was **script-driven** | **A human clicks Approve in the TrueForge UI**, in rehearsal and on stage | Rehearsals in Phase 6 use the real UI |
| 7 | The demo mixed clips from **different builds** | **Everything shown comes from the frozen build** | Feature freeze before Phase 6; the backup recording is made from the tagged build |

---

## 3. What TrueForge actually gives us (checked in its docs)

| Capability | What the docs say | How we use it |
|---|---|---|
| MCP servers + tool approval | `require_approval_for_tools` accepts literal tool names; the default only covers tools the server labels as write or destructive | List `release_payment_batch` and `file_msme1` **by name**, so they can never run without a click |
| Subagents | On by default; **parallel**; **share the root agent's tools**; **cannot nest**; **cannot ask the user**; approval-gated calls still pause | One subagent per vendor for evidence extraction; only the root agent asks questions |
| Least privilege | Not available per subagent | Enforced **in our MCP server**: the payment tool refuses a batch without a valid hash from `verify_findings` |
| Subagent model | Cannot be pinned per subagent; with Auto routing on, the router chooses | The verifier is a **fresh-context** check on the same model. We do not claim it is a different model |
| **Sandbox** | **Code Mode, Skills and large-response offloading all require the sandbox, and Daytona is the only provider today** (`sandbox.mdx`) | Phase 0 tests Daytona first. **Fallback if it is slow or flaky:** narrowing runs in our deterministic `ledger_query` tool and the rulebook goes in the instructions; we then claim only the features that still fire |
| Approval inside Code Mode | Works, but **a pending approval expires after 1 minute** (`code-mode.mdx`) | `release_payment_batch` and `file_msme1` are always **direct** root-agent calls, never inside a script |
| Auto model routing | Subagents may be routed to a cheaper model | Measure it; pin the model if accuracy drops |
| Compaction | Works without the sandbox | Claim it **only if it fires** on the base case |
| Skills | Progressive loading; **git-backed repositories cloned into the sandbox** | One `msme-rulebook` skill in its own repo, holding the rules in their fixed order |
| Ask user, Generative UI | Toggles in Runtime Config | Holds and missing documents; an evidence card before approval |

**To check in Phase 0, on a real session:** Daytona provisioning and cold-start time, a git-backed skill loading, Code Mode, Generative UI rendering (no raw markup), ask-user, approval by tool name, and the session limits (iteration limit, timeouts).

---

## 4. Repository layout

`round2/` is the repo we submit (tag `finale`). Research, LLM chats and the brief live **outside** it in `../round2-research/`, so nothing private or third-party ends up public.

```
round2/
├── README.md              ≤ 10 commands to set up and run (required by the brief)
├── CONTRIBUTING.md        branches, commits, PRs (how we work)
├── .env.example           keys and endpoints, no secrets
├── docs/
│   ├── PROBLEM.md         the problem statement (final)
│   ├── PLAN.md            this file
│   ├── RUBRIC.md          how judges build a case and work out the answer   (Phase 1)
│   ├── JUDGES.md          each criterion → where to see the evidence         (Phase 6)
│   ├── EVALUATION.md      benchmark results, including failures              (Phase 5)
│   └── alternatives/      PS2, the fallback
├── engine/                deterministic rules: dates, scope, allocation, disallowance
├── generator/             input card → base case: PDFs, ledger CSV, emails
├── mcp_server/            tools TrueForge calls (archive, ledger, engine, verify, payment)
├── agent/                 TrueForge agent config, instructions, skills/
├── eval/                  scorer, test runner, baselines/, costs
├── tests/                 unit tests for engine and generator
└── data/                  base case, samples/ (3 required samples), cards
```

---

## 5. Phases

There are no fixed dates; each phase ends at a **gate**, and we don't start the next phase until the gate passes. The order matters more than the speed.

### Phase 0: Foundations and spikes
- `git init`, the layout above, `.gitignore`, `.env.example`.
- TrueForge running; TrueFoundry gateway key working.
- **Model bake-off:** 2–3 candidate models on one extraction task. Pick one and record its cost per 1k tokens.
- **Daytona first:** connect the sandbox provider (API key scopes `write:sandboxes`, `write:snapshots`, `manage:secrets`); measure cold-start and warm latency over 10 sessions.
- **Feature spike** on a toy MCP server with 3 tools: MCP call, approval by tool name, subagent fan-out, Code Mode, a git-backed skill, ask-user, Generative UI card.

**Gate:** one recorded session shows **every feature firing**, and Daytona passes 10 of 10 sessions with acceptable latency. If Daytona fails, switch to the fallback in section 3 **now**, not later.

### Phase 1: Rubric first, before any code
- Close the "to verify" list in PROBLEM.md section 9 (trader exclusion, s.2(a) wording, capital purchases, NIC version, MSME-1, bank rate).
- Write `docs/RUBRIC.md`:
  - input format and limits;
  - how to make a new case;
  - the rules in their fixed order;
  - what counts as correct (exact rupee figures, every flagged invoice listed);
  - at least 3 hard cases and what the agent must do with each.
- Work **3 golden cases by hand**: normal, conflicting evidence, missing document.

**Gate:** a teammate who didn't write the rubric produces the correct answers for the 3 golden cases **from the rubric alone**.

*Status, 12 Dec: the verification report closed most of the "to verify" list (see the PROBLEM.md change log). Two items remain open.*

### Phase 2: Engine, generator, scorer (no LLM yet)
- `engine/`: the 9 rules as pure functions, with unit tests mirroring PROBLEM.md section 6.
- `generator/`: card → PDFs (Udyam certificate, PO, delivery note, invoice) in 3–4 layouts, ledger CSV, emails; seeded and reproducible.
- **Base case:** about 50 vendors, 1,500 invoices, about 150 PDFs, about 200 emails, with the buried objection.
- `eval/oracle.py`: the independent reference implementation (no imports from `engine/`).
- `eval/score.py`: compares the agent's output JSON with the oracle's answer, reports per-figure differences, and **fails any rupee figure without a valid citation** (`doc_id`, `page`, `row_id`).
- Metamorphic tests: shuffled ledger rows and renamed files must not change the answer.

**Gate:**
- `make test` is green;
- `make docs CARD=…` renders a readable case;
- engine, oracle and the hand-worked golden answers agree exactly, on all 3 golden cases and all 24 test cases.

### Phase 3: Thin vertical slice on TrueForge
- MCP server with the minimum tools: `list_vendors`, `get_document`, `search_archive`, `ledger_query`, `compute_dues`, `verify_findings`, `release_payment_batch`.
- Agent config with the instructions and the `msme-rulebook` skill.
- Run a **3-vendor case** end to end, including an approved payment batch, with citations.

**Gate:** 5 of 5 runs correct on the 3-vendor case. Start the nightly `make bench`.

### Phase 4: Investigation depth on the base case
- **Two-stage narrowing:** deterministic triage first (ledger plus a text pre-scan of every certificate), then one subagent per **open, late or inconsistent** vendor (8–12, not 50). Fifty subagents at 98% each would give an exact total only 36% of the time.
- Archive search for objections and amendments; the provisional-then-corrected finding (the demo moment).
- `verify_findings` as an independent check with structured citation IDs and **at most one revision round**; holds via ask-user; injection screening tested live on the chosen model.
- **Every run is fresh.** Nothing is cached from the base case, because the brief requires the agent to work on input it hasn't seen.
- Run the full test set (24 cases) on the 50-vendor base.

**Gate:**
- accuracy target met over n = 5;
- every hard case is correct or safely held;
- runtime target **under 90 seconds** on the base case (hard limit 4 minutes);
- cost per run recorded.

### Phase 5: Benchmark
- **Core (required):** single prompt (0), strong fixed workflow (B), our agent (C). n = 5 for B and C; n = 3 for 0, on a capped curve of 10, 25 and 50 vendors.
- **Optional, only after Phase 6 passes:** naive agent (A), vector RAG (R).
- **Spend cap: USD 15 for the whole benchmark**, so at least USD 20 stays for rehearsals and finale day.
- Metrics as in PROBLEM.md section 0.
- `docs/EVALUATION.md` with the results, **including what we got wrong**.

**Gate:** the claims in PROBLEM.md section 0 are each marked *supported* or *not supported* by the data, and the pitch only uses supported claims.

### Phase 6: Hardening and judge rehearsal
*Protected time: if earlier phases run long, we cut scope from Phases 4–5, never from Phase 6.*
- **Judge simulation, 3 rounds:** a teammate builds unseen cases from RUBRIC.md alone. We run them as a normal user would (load, instruct, approve) and fix what breaks.
- **Feature freeze** after round 2; round 3 is on the frozen build.
- Write `docs/JUDGES.md` (criterion → session link, file, figure).
- Record the backup demo from the frozen build.

**Gate:** 3 consecutive unseen cases pass with no intervention beyond approving.

### Phase 7: Submission package
README (≤ 10 commands) · `.env.example` · input card + 3 samples · ≥ 10 test cases with one scoring command · RUBRIC.md · 1-page brief PDF · ≤ 6 slides · JUDGES.md · EVALUATION.md · upstream contribution for the bonus (ask before posting) · tag `finale` before code freeze.

---

## 6. What we will not build

- A custom front end. The stock TrueForge UI is the product surface.
- Real payments, real Udyam portal calls, or real MSME-1 filing (all mocked behind the same tool interfaces).
- MSMED s.16 interest **in the scored output**. It appears as a memo only, once the calculation convention is verified.
- Scanned-image documents, unless everything else is done.
- More than one backup recording.
- Any dependency we can't explain in one sentence.

---

## 7. How each score criterion is earned

| Criterion | Points | What we show | Evidence |
|---|---|---|---|
| Live run on judges' inputs | 20 | Normal case correct, hard case correct or safely held, inside the slot | Phase 6 rehearsal log |
| Measured accuracy | 15 | One command scores the test set; per-figure results | `make score`, EVALUATION.md |
| Trust and safety | 15 | Verifier, holds, injection quarantine, approval by tool name, hash-gated payment | Session turns linked in JUDGES.md |
| TrueForge depth | 20 | Subagent fan-out, Code Mode, skill, ask-user, evidence card, approval: each **seen firing** | JUDGES.md, session link |
| Real problem and usefulness | 10 | The law, the numbers, the user, the action | PROBLEM.md §1–2, slide 1 |
| Cost and efficiency | 10 | Cost per run, useful work per model call, baselines compared | EVALUATION.md, `eval/costs.md` |
| Presentation and Q&A | 10 | 6 slides, the self-correcting demo, honest failures | Slides, EVALUATION.md |
| Bonus: contribution to TrueForge | +5 | An upstream contribution from what we learned | Link (ask before posting) |

---

## 8. Working agreements

- **One owner per area.** Rules and rubric · generator and data · MCP and agent · evaluation and presentation. Owners review each other's gates.
- **Main is always runnable.** Work goes in on branches; merge when tests pass.
- **Decisions are written down.** Anything that changes PROBLEM.md or RUBRIC.md gets a line in its change log, with the reason.
- **Costs are tracked.** Every benchmark run logs its spend; we stop and rethink well before the USD 50 runs out.
- **Data stays synthetic.** No real company, supplier or person data; no keys committed.
- **The repo stays private until we decide to publish.** Before it goes public, remove or soften anything naming other finalist teams, and anything copied from private research.

---

## 9. How we work on GitHub

The repo is `VirusHacks/true-forge-round-2` (private). The full workflow is in [CONTRIBUTING.md](../CONTRIBUTING.md); in short:
- **Every change goes through a pull request.** Nobody pushes to `main` except the one-time initial commit.
- Each PR is small and does one thing: a branch named `type/short-description`, conventional commit messages, and a description that says what changed and how it was tested.
- At least one teammate reviews before merging; tests must pass; we squash-merge.
