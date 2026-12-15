# Run it yourself: from a cold laptop to an approved review

Every command below has been verified end-to-end (uploading fresh case ZIPs, reviewing live in TrueForge, and
approving both actions by hand). Run all commands from the repository root.

## 1. What is running

Four programs, each in its own terminal (or all together with `docker compose up -d --build && docker compose run --rm setup`), plus a browser:

| Terminal | Command | What it is | Address | Ready when you see |
|---|---|---|---|---|
| 1 | `make trueforge` | TrueForge 0.189.0: runs the agents, every model call, Vision OCR, the approvals | http://localhost:8790 | `Agent server listening on http://localhost:8790` |
| 2 | `make mcp` | Our harness: MCP tools (graph, packs, rules, checks), REST API, client ops & alerts | http://localhost:8765 | `StreamableHTTP session manager started` |
| 3 | `make router` | Finance-Aware 4-Tier Router (`msme-review-routed`: Tax-At-Risk SA 320 + ±3d boundary) | http://127.0.0.1:8780 | `harness finance router on http://127.0.0.1:8780` |
| 4 | `make web` | MSME Close Desk, the website (use `make web-prod` for standalone demo mode) | http://localhost:3000 | `✓ Ready in …` |

Start them in this order. The website talks to the harness; the harness and TrueForge talk to each other (TrueForge
calls our tools with the `MCP_TOKEN` from `.env`, and routes `msme-review-routed` through `:8780`).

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

Open **five terminal tabs** (Cmd+T). In **each** tab, first go to the repo folder (the Makefile lives there; from
the parent folder `make` says "No rule to make target"):

```bash
cd ~/Desktop/Hackathons/iit-true-forge/round2
```

Then one command per tab. The first four keep running; do not paste them into one tab.

```bash
make trueforge            # tab 1: wait for "Agent server listening on http://localhost:8790"
make mcp                  # tab 2: wait for "StreamableHTTP session manager started"
make router               # tab 3: wait for "harness finance router on http://127.0.0.1:8780"
make web                  # tab 4: wait for "✓ Ready"
make demo-check           # tab 5: must end with "GO: 17 of 17 checks passed"
```

Then open **http://localhost:3000** in Chrome (click **Show me around** on Home for a 30-second interactive tour, or go straight to `/review`). If `demo-check` says NO-GO, it prints which check failed and what to do (section 8 has the common ones).

## 4. Run a review (what you do on stage)

1. **Pick the input** on *New review* (`/review` — click **Where does everything go?** for a guided highlight):
   - drop the judges' **ZIP** onto the dropzone (the 4-card ZIP guide underneath explains every file), or
   - open a built-in case (worked examples G1–G3, scanned Vision OCR case S1, judge-style edits J01–J12, base, hard, or held-out hard-2).
2. Review the loaded counts, pick the AI Routing Mode (**Finance Router (Recommended)** uses `msme-review-routed` on `:8780`, or **Standard** uses single-model `msme-review`), and click **Start review of …**.
3. Watch the live 5-stage progress bar and supplier tiles fill in as `start_case`, parallel subagents (`investigate-V01` …), `compute_review`, and `verify_findings` run. Click **TrueForge session** on the right anytime to inspect the raw session.
4. **Approve.** When the live progress reaches **Your approval**, open the **TrueForge session** drawer and press **Approve once** under `release_payment_batch` and again under `file_return`. Nothing is paid or filed until you do.
5. Click **Open full results →** (and press **Explain these results** for an interactive walkthrough of every figure, or hover/click any `?` icon). Typical time: 15–40 s for a judge's case, about 1–2 minutes for the 600-invoice hard case.

Then show what the finance team gets across the five tabs on `/report`:

| Tab | Shows |
|---|---|
| **Summary** | Plain-English verdict, four explained KPIs (`?` tooltips), status donut, top suppliers, payment timing, and "What reading the documents changed" with clickable source chips |
| **Suppliers** | Each supplier's facts with verbatim quotes; click any quote to open the PDF/image page; lineage chain (*evidence → fact → rule → rupee*) per invoice |
| **Action list** | Missing documents (with 1-click copyable vendor request email), payment batch approval, Form MSME-1 due date, and s.16 interest memo |
| **Audit pack** | Printable tax-audit schedule (Form 3CD cl. 22), MCA Form MSME-1 V3 (4-bucket breakdown), held items, actions tied to the SHA-256 findings hash, TrueForge session link, and CSV export |
| **Agent trail** | Architecture timings, Finance-Aware Router decisions (risk class, SA 320 materiality, ₹ at risk, cost), guardrails that fired, and step-by-step replay |

For day-to-day operations all year, open **Clients** (`/clients`) for 1-click **Mark Paid**, **Add / Scan Invoice** (Vision OCR), the **12-Month FY Tracker (`Apr`–`Mar`)**, and the sidebar **Alerts** bell drawer.

## 5. What input goes where

A case is one folder; for upload, ZIP its contents (or the folder; both work).

| File | What it holds | Columns / format |
|---|---|---|
| `case.yaml` | Company, tax year, review date, tax rate | `case_id`, `company: {name, gstin}`, `tax_year: {start, end}`, `as_of` (after the year end), `tax_rate` |
| `vendor_master.csv` | One row per supplier | `vendor_id, vendor_name, gstin, udyam_number, msme_flag (Y/N), msme_category` |
| `ledger.csv` | Invoices, payments, credit notes, whole rupees before GST | `entry_id, date, vendor_id, type (INVOICE/PAYMENT/…), doc_no, amount, reference, po_no, expense_type` |
| `grn.csv` | When goods were received, per invoice | `grn_no, invoice_no, received_on` |
| `documents/` | PDFs (text or scanned images) and `.png`/`.jpg`/`.jpeg` scans: Udyam certificates, POs, amendments, invoices | any file names; read by content (Vision OCR via `msme-ocr` for scans) |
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

`Ctrl+C` in each of the four terminals. Nothing keeps running and nothing is lost: every review is saved in
`runs/<case>-<time>/` (result, facts, actions, checkpoint) and reopens from **Results** next time.
