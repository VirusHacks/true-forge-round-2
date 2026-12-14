# Demo runbook: the 12-minute slot

## Before the slot (on the laptop, 15 minutes early)
1. Phone hotspot ready as a backup network. Laptop on power.
2. Start the services (three terminals): `make trueforge`, `make mcp`, `make web`.
3. `make demo-check` must print **GO**. If not, follow the fix it prints.
4. Warm up: run G1 once in the app and approve both steps (about 20 s), so the gateway and TrueForge are warm.
5. Open the app at `localhost:3000/review` full-screen; the slides on the second screen. `localhost:3000/how` plays the
   animated workflow graph if you need it for a question.

## The slot

| Time | Do | Say |
|---|---|---|
| 0:00 | Take the judges' two inputs (folder or ZIP). Upload the **normal** case and press **Start review** at once | "It starts now and keeps running while I talk." |
| 0:15 | Slide 1 | The user, the money: s.37(2)(g) disallowance, s.16 interest, MSME-1 |
| 1:00 | Slide 2 | Why one prompt fails (measured), why the model only reads evidence |
| 1:45 | Back to the app: the session shows the subagents; the register fills in | "Each subagent gets one supplier's evidence pack; the tools refuse anything not on the page." |
| 2:30 | Evidence card appears; **approve the payment batch**, then **approve the MSME-1 filing** | Point at the approval in the TrueForge session |
| 3:00 | Answer sheet: check two invoices against the judges' hand answer; open one "How this was worked out" and one source PDF | "Every figure links to its file, page or row." |
| 3:15 | Switch to **Overview**, then **To do** and **Audit pack** (they follow the review just approved) | "This is what the finance team gets: the exposure, what to do before closing the books, and an audit pack the tax auditor can check." |
| 3:30 | Load the **hard** case, press Start review | |
| 3:45 | Slides 3–4 (architecture, trust) while it runs | |
| 5:00 | Hard case result: show what was held and why, or the changed invoice and its trace | "Safely flagged, never guessed." |
| 5:30 | Slide 5 (results, cost) and slide 6 (limitations) | |
| 6:00 | Stop. Questions | |

If the hard case is still running at 6:00, leave it: it counts if it finishes before the questions end.

## If something goes wrong
- **A step waits:** it is waiting for approval, so approve it in the session.
- **The model provider errors (429/5xx):** TrueForge retries. If it persists, `make register MODEL=truefoundry/claude-haiku-5-5` switches the model (a settings change, so only between runs, never during the judged run).
- **The app is unreachable:** use the TrueForge UI directly at `localhost:8790`, agent `msme-review`; load the case with `curl -X POST localhost:8765/api/active-case -d '{"case":"..."}'`.
- **A review is "in progress" when loading:** the app asks to reset it; say yes only if no judged run is active.

## Likely questions, short answers
- **Why not one big prompt?** Measured: on the hard case one prompt scores 0–0.2% or runs out of output; our harness is exact on every run.
- **How do you know the answers are right?** An independent oracle with no shared code agrees with the engine on 405 random cases and catches 10 of 10 planted rule bugs; the judge set and random rehearsal inputs are scored against it.
- **What does the model actually decide?** Only what the documents say (category, signed terms, objection dates). Code applies the law and computes every rupee.
- **What if the model makes something up?** `record_facts` refuses any quote not on the cited page, evidence from another supplier, or a dropped purchase order, with an error the model must fix.
- **Prompt injection?** Documents are data; injected instructions are quarantined and the supplier is held. The model cannot set a figure or approve anything.
- **Why DeepSeek and not Claude Opus?** All four models we tried were exact on every case; DeepSeek costs about $0.004 per normal case against $0.27 on Opus.
- **What breaks it?** See FAILURE_MODES.md: scanned documents (held), forged documents (believed), one review at a time.
- **Does it generalise?** The harness is domain-agnostic: a trade-finance LC domain runs on it unchanged.
