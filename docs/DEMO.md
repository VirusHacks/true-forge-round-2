# Demo runbook: 6 minutes of demo, then 5 minutes of questions

The rule that shapes this plan: during the judged run we may only load the input, type the instruction, and approve
or reject steps. A result counts if it finishes before the questions end. So start each case at once, talk while it
runs, and never touch code, prompts or settings after the freeze. The agent never asks a question: anything it
cannot settle is held, so the only clicks are the two approvals.

## Before the slot (on the laptop, 20 minutes early)
1. Laptop on power; phone hotspot ready as the backup network.
2. Start the services: `make trueforge`, `make mcp`, `make router`, and `make web-prod` (or `docker compose up -d --build && docker compose run --rm setup` for all containers including the Finance-Aware Router).
3. Run `make demo-check`. It must print **GO**: every check is PASS, including "the agent holds instead of asking
   questions" (if that one fails, the registration is stale: run `make register`).
4. Warm up: run G1 once in the app and approve both steps (about 15 s), so the gateway and TrueForge are warm.
5. One screen, two windows side by side: the app at `localhost:3000/review` on the left and the TrueForge session on
   the right, so the approvals and the results are both in view. The slides go on the second screen.
6. Have the judges' format at hand: a case folder or ZIP in our input-card format (README, "Input card").

## Playwright Stage Choreographer (Optional Presenter Autopilot)

To eliminate manual clicking on stage while keeping 100% presenter pacing (and strict live human approval), run:

```bash
make demo-zips                                        # builds practice ZIPs in runs/demo-zips/ (G2, S1 scanned, G1, hard-2)
make demo-run                                         # local :3000 — pauses at dropzone for Judge ZIP (Enter advances each beat)
make demo-run ZIP=runs/demo-zips/G2_practice.zip      # quick 20s practice run (PO amendment + objection)
make demo-run-aws                                     # live AWS (https://d1zk9miidndlvy.cloudfront.net)
make demo-run MODE=review-only ZIP=... ZIP2=...       # pure Year-End Review (Normal + Hard judge ZIPs)
make demo-run AUTO=1 ZIP=runs/demo-zips/G2_practice.zip  # auto-timed mode for backup video recording
```

The script (`scripts/demo/demo_runner.mjs`) drives your installed Google Chrome, spotlights each proof beat (TrueForge subagents & MCP calls, uploaded PDF/email citation modal, per-figure Lineage, SHA-256 Findings Hash, idempotent Actions ledger, Finance-Aware Router table, and optional 75s All-Year Clients + Neon Alerts finale), and **never auto-clicks Approve** — it pauses cleanly so a human approves both actions live in TrueForge.

## The slot

| Time | Do | Say |
|---|---|---|
| 0:00 | Take both inputs. Upload the **normal** case, press **Start review** | "It starts now and runs while I talk." |
| 0:10 | Slide 1: the user and the money | "A late payment to a micro or small supplier makes the purchase non-deductible this year (s.37(2)(g)), and the buyer owes interest at three times the bank rate (MSMED s.16)." |
| 0:50 | Slide 2: why the law needs evidence, not the ERP | "The due date lives in certificates, signed POs and objection emails, so the model reads them and code does the arithmetic." |
| 1:30 | App: the normal case has finished. **Approve the payment batch**, then **approve the MSME-1 filing** in the session | "TrueForge asks a person for both. Nothing moves without that." |
| 1:50 | Answer sheet: check the total and one invoice against the judges' hand answer; open its source PDF | "Every figure links to a file, page or row." |
| 2:15 | Upload the **hard** case, press **Start review** | |
| 2:20 | Slide 3: what TrueForge runs (session, one subagent per flagged supplier in parallel, MCP tools, approvals, Generative UI) | Point at the subagents in the session as they appear |
| 3:20 | Slide 4: trust. The tools refuse a quote that isn't on the cited page; a document that gives instructions or claims a payment the ledger doesn't show is quarantined and its supplier held | |
| 4:15 | App: the hard result. Show what was held and why, or the invoice that changed, with its trace | "Safely held, never guessed." |
| 5:00 | Slide 5: results and cost. 54 of 54 exact on the final release; 600 invoices in about a minute for $0.08; one prompt gets 0 of 600 | |
| 5:40 | Slide 6: limits, in one line each | |
| 6:00 | Stop. Questions | |

If the hard case is still running at 6:00, leave it running: it counts if it finishes before the questions end.

## If something goes wrong
- **A step is waiting:** it is waiting for an approval; approve it in the session.
- **The model provider errors (429/5xx):** TrueForge retries on its own. Wait. Switching the model is a settings
  change, which is not allowed during a judged run.
- **The app is unreachable:** use the TrueForge UI at `localhost:8790`, agent `msme-review`, and load the case with
  `curl -X POST localhost:8765/api/active-case -d '{"case":"<folder>"}'`.
- **"A review is in progress" when loading:** the app offers to reset it. Say yes only if no judged run is active.
- **Our own setup fails:** show the backup recording. Live-run marks are then capped at 7 of 20, so use it only as a
  last resort.

## Likely questions, short answers
- **Why not one big prompt?** Measured on the final code: on the 600-invoice case one prompt gets 0 of 600, and
  TrueForge alone (subagents, no harness) also 0 of 600. With the harness: 600 of 600 in about a minute.
- **What does the model actually decide?** What the documents say: the certificate's category, signed credit terms,
  whether an email is an objection and on which date, and whether a document must be quarantined. On a clean case
  little is flagged, so the model mostly runs the steps. Code applies the law and computes every rupee.
- **How do you know the answers are right?** Every case has a hand-checkable expected answer, scored by
  `make score` with no model calls. An oracle with no shared code agrees with the engine on 405 random cases and
  catches 10 of 10 planted rule bugs. It shares our reading of the law, so it catches coding errors, not
  interpretation errors; the worked examples in RUBRIC.md pin the interpretation.
- **What if the model makes something up?** `record_facts` refuses a quote not on the cited page, evidence from
  another supplier, or a dropped purchase order, and the model must fix it.
- **Prompt injection, worded without "ignore" or "AI"?** Any document that claims a payment, settlement or adjustment
  the ledger does not show, or tells the reader what to record, flags the supplier for the model. The model
  quarantines it and the supplier is held. Payments only ever come from the ledger. An independent audit's reworded
  note is now a test case (`cases/redteam/R1`), exact live.
- **Which TrueForge features ran in this session, and which are only configured?** Ran: the session and turns, MCP
  tools with selective deferred tool loading (`preload_tools`), native approval on both actions, parallel subagents,
  Generative UI, Vision OCR (`msme-ocr` on native `google-gemini/gemini-3-5-flash` when a scanned PDF/image is present),
  and the Finance-Aware 4-Tier Router (`msme-review-routed` across GLM / DeepSeek / Haiku / Sonnet). Configured and
  verified separately: compaction past 80K tokens, the git-backed Daytona skill/sandbox variant (`msme-review-skills`),
  and the paused read-only weekly watch schedule (`msme-due-watch`). Say exactly this; never claim more.
- **Why DeepSeek and not Claude?** Every model we tried through the harness was exact on the final cases except
  gpt-oss (one silent error in 600 invoices). DeepSeek costs about $0.004 per normal case.
- **Has CI ever passed?** GitHub Actions never started on this account: billing blocks every job. The checks run
  locally before every merge (801 tests, about 40 s) and `make demo-check` ran them again before this slot.
- **Was this built in the window?** Our Round 2 work started on 11 Dec. The first code was written locally and
  committed on 12 Dec as a stack of branches, which is why large pieces land minutes apart. The upstream TrueForge
  issues filed on 11 Dec come from using TrueForge in Round 1, and the reused Round 1 code (`VirusHacks/forge`) is
  declared in the README. (Team: confirm these dates before the slot.)
- **What breaks it?** See FAILURE_MODES.md: blank/illegible or handwritten scans fail closed (`MISSING_CERTIFICATE`),
  forged certificates with valid syntax cannot be cryptographically verified without live Udyam portal integration, and
  one active review runs per harness process (`HTTP 409` guards concurrent overwrites). Printed scanned PDFs and PNG/JPG
  scans ARE supported via TrueForge Vision OCR (`msme-ocr`, proven live on `cases/scanned/S1`).
- **Does it generalise?** The harness is domain-agnostic: a trade-finance letter-of-credit domain runs on it with no
  edits under `harness/`.
