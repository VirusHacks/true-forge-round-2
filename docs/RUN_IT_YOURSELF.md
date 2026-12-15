# Run it yourself: from a cold laptop to an approved review

Every command below has been verified end-to-end (uploading fresh case ZIPs, reviewing live in TrueForge, and
approving both actions by hand). Run all commands from the repository root.

## 1. What is running

Three programs, each in its own terminal, plus a browser:

| Terminal | Command | What it is | Address | Ready when you see |
|---|---|---|---|---|
| 1 | `make trueforge` | TrueForge 0.189.0: runs the agents, every model call, the approvals | http://localhost:8790 | `Agent server listening on http://localhost:8790` |
| 2 | `make mcp` | Our harness: the MCP tools (graph, packs, rules, checks) and the website's data API | http://localhost:8765 | `StreamableHTTP session manager started` |
| 3 | `make web` | MSME Close Desk, the website | http://localhost:3000 | `✓ Ready in …` |

Start them in this order. The website talks to the harness; the harness and TrueForge talk to each other (TrueForge
calls our tools with the `MCP_TOKEN` from `.env`).

## 2. One-time setup (a new laptop only)

You need Node 20+, `uv` (Python) and Chrome. On our laptop this is already done; skip to section 3.

```bash
cp .env.example .env      # then edit .env: TFY_API_KEY = the TrueFoundry key, MCP_TOKEN = any long random string
make setup                # Python packages (uv) and the website's packages (npm)
# start terminals 1, 2 and 3 as in section 3, then once:
make configure            # tells TrueForge about the model gateway, our MCP server (with the token) and the agents
```

TrueForge remembers this in its own database, so `make configure` is needed only once per laptop (or after changing
the model or the token). Never paste `.env` anywhere; it holds the keys.

## 3. Every time: start, check, open

Open **four terminal tabs** (Cmd+T). In **each** tab, first go to the repo folder (the Makefile lives there; from
the parent folder `make` says "No rule to make target"):

```bash
cd ~/Desktop/Hackathons/iit-true-forge/round2
```

Then one command per tab. The first three keep running; do not paste them into one tab.

```bash
make trueforge            # tab 1: wait for "Agent server listening on http://localhost:8790"
make mcp                  # tab 2: wait for "StreamableHTTP session manager started"
make web                  # tab 3: wait for "✓ Ready"
make demo-check           # tab 4: must end with "GO: 11 of 11 checks passed"
```

Then open **http://localhost:3000/review** in Chrome. If `demo-check` says NO-GO, it prints which check failed and
what to do (section 8 has the common ones).

## 4. Run a review (what you do on stage)

1. **Pick the input** in the left column of *Run a review*:
   - a built-in case (worked examples G1–G3, judge-style edits J01–J12, base, hard, the held-out hard-2), or
   - the judges' case: **Upload your own case as a ZIP**. It is checked as it arrives; a row problem holds only the
     invoices it touches, a missing file or column stops with a plain message.
2. The left column says *"S31N-G1 is loaded. 6 documents and 8 emails for 3 suppliers."* Press
   **Start review of …** (agent *Standard*).
3. The middle pane is the live TrueForge session. You will see `start_case`, one subagent per flagged supplier
   (`investigate-V01` …), `compute_review`, `verify_findings` and the evidence card. The right column (the register)
   fills in as it goes: suppliers investigated, then the totals and every invoice.
4. **Approve.** When the session shows **"2 tools need your input"**, open **Agent steps** (or press the ↓ arrow on
   that bar) and press **Approve once** under `release_payment_batch` and again under `file_return`. Nothing is
   paid or filed until you do.
5. Done. The register says *Payment batch approved*. Typical time: 15–40 s for a judge's case, about 2 minutes
   for the 600-invoice hard case (start it before you talk through the slides).

Then show what the finance team gets:

| Tab | Shows |
|---|---|
| **Overview** | The headline (what cannot be deducted), the four key figures, the "before you close the books" checklist |
| **Suppliers** | Each supplier's facts with quotes; click a quote to open the page; *How?* on any invoice shows the working |
| **To do** | Documents to request (with a copyable request email), payments to release, MSME-1, interest owed |
| **Audit pack** | Tax-audit schedule with sources, MSME-1, held items, actions, findings hash, the TrueForge session link; CSV and *Print or save as PDF* |
| **How it works** | The animated graph and the four diagrams |

These pages follow the review you just approved. To look at an older one, use the **Review** picker in the top bar.

## 5. What input goes where

A case is one folder; for upload, ZIP its contents (or the folder; both work).

| File | What it holds | Columns / format |
|---|---|---|
| `case.yaml` | Company, tax year, review date, tax rate | `case_id`, `company: {name, gstin}`, `tax_year: {start, end}`, `as_of` (after the year end), `tax_rate` |
| `vendor_master.csv` | One row per supplier | `vendor_id, vendor_name, gstin, udyam_number, msme_flag (Y/N), msme_category` |
| `ledger.csv` | Invoices, payments, credit notes, whole rupees before GST | `entry_id, date, vendor_id, type (INVOICE/PAYMENT/…), doc_no, amount, reference, po_no, expense_type` |
| `grn.csv` | When goods were received, per invoice | `grn_no, invoice_no, received_on` |
| `documents/` | Text PDFs: Udyam certificates, purchase orders, amendments, invoices | any file names; read by content |
| `correspondence/` | Emails as `.txt` with `From:`, `To:`, `Date:`, `Subject:` headers, a blank line, then the body | objections, rectifications, term changes |

Spreadsheet edits are fine: `₹`, Indian commas, `05/03/2027` (day first), renamed or reordered columns.

**How a judge makes a case** (docs/RUBRIC.md section 2): copy `cases/base/` or a sample and make one to three
changes: edit a date or amount in `ledger.csv` / `grn.csv`; add an email from `cases/templates/` (an objection
counts only if dated within 15 days of receipt); or change a supplier's documents through `cases/base/overlay.yaml`
and `make case`. The expected answer is the base answer sheet with the touched rows recomputed by the rubric's
seven steps.

**Make a fresh judge-style pair yourself** (what the rehearsal used), no model and no cost:

```bash
uv run python -m domains.msme_43bh.generator rehearse --seed 41      # any number; prints both edits
cd cases/rehearse/s41/S41N/case && zip -qr ~/Desktop/S41N.zip . && cd -
cd cases/rehearse/s41/S41H/case && zip -qr ~/Desktop/S41H.zip . && cd -
```

Upload the two ZIPs, run them, then check the answer:

```bash
make score RESULT=runs/<the run folder>/result.json CARD=cases/rehearse/s41/S41N/card.yaml CASE=cases/rehearse/s41/S41N/case
```

The run folder is printed by `curl -s localhost:8765/api/active-case` (`run_dir`), and is the newest folder in `runs/`.
The samples have their answers in `ANSWERS.csv`.

## 6. Without the website

```bash
make run CASE=samples/G2/case        # the agent headlessly; approvals are answered by policy (benchmarks only)
make testset                         # the 15-case test set, live, with the score (about $0.10)
make test                            # the no-model suites, free
```

## 7. Change the model

```bash
make register MODEL=truefoundry/claude-haiku-5-5     # or truefoundry/deepseek-v4-1-flash (the default)
```

Only between reviews, never during the judged one. Opus and Sonnet work too but cost 30–65× more for the same score.

## 7b. Finance-Aware 4-Tier Router & Vision OCR

```bash
make router               # Finance-Aware Router on :8780 (or runs automatically in docker compose up)
make configure            # registers truefoundry, google-gemini, harness/harness-router + all 4 agents (msme-review, msme-review-routed, msme-ocr, msme-due-watch)
make calibrate            # after new benchmark runs: rebuild config/router.calibration.json
```

In *Run a review* select **Finance Router (SA 320 Multi-Model)** (`msme-review-routed`) from the Agent dropdown, or run
headlessly with `--agent msme-review-routed` via `uv run python -m harness.eval.runner`. The audit pack shows every
tier, risk class, SA 320 materiality escalation, and cost. Scanned PDFs (like `cases/scanned/S1`) are automatically
transcribed via TrueForge's `msme-ocr` agent and cached under `runs/ocr_cache/`. Details: [ROUTING.md](ROUTING.md).

## 8. When something goes wrong

| You see | Do |
|---|---|
| `demo-check` NO-GO on "TrueForge answers" / "app answers" | That terminal is not running or failed; restart it |
| A port is already in use | `lsof -nP -iTCP:8790 -sTCP:LISTEN` (or 8765, 3000) shows the old process; stop it, start again |
| The middle pane is blank or grey | TrueForge (terminal 1) is not running |
| "A review of … is in progress" when loading | Say yes to reset it, unless that is the judged review |
| *Start review* shows an error | Check terminal 2; restart `make mcp`, load the case again, press Start review |
| Nothing moves for a minute after Start review | Look in the session for **2 tools need your input**: it is waiting for your approval |
| A model error (429/5xx) in the session | TrueForge retries; if it persists, switch to Haiku (section 7) between reviews |
| The register says "Held for a document" | Correct behaviour: the evidence cannot settle it; *To do* says what would |

## 9. Stop everything

`Ctrl+C` in each of the three terminals. Nothing keeps running and nothing is lost: every review is saved in
`runs/<case>-<time>/` (result, facts, actions, checkpoint) and reopens from the **Review** picker next time.
