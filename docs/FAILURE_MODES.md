# Where it breaks: failure modes, guardrails and open risks

> We attacked our own prototype the way a judge, a spreadsheet or a bad actor would, before anyone else could.
> Every "tested" row is a test in `tests/test_breakit.py`, `tests/test_judge_anomalies.py`, `tests/test_judge_set.py`
> or `tests/test_mcp_workflow.py`. The rule we hold ourselves to: **the right answer, or a named hold that says
> what would resolve it. Never a silent wrong figure, a negative total or a crash.**

## 1. Live run: what a judge's edited case can do to us

Probes edit a fresh copy of the G1 sample (truth: ₹1,80,000 disallowed) and run the harness without a model.

| Judge or spreadsheet edit | Before (12 Dec, morning) | Now |
|---|---|---|
| Amount typed `2,40,000`, `₹240000`, `240000.00` | Invoice held (`INVALID_ROW`) | ✅ read as 240000 |
| Date typed `10-Mar-2027`, `Mar 10, 2027`, `2027/03/10`, `10.03.27` | Invoice held | ✅ read (day first) |
| **US date `3/10/2027` (Mac Excel)** | ❌ **read as 3 Oct, ₹0, no warning** | ✅ held `IMPLAUSIBLE_DATE`: the receipt would be after the review date |
| Column renamed `Vendor ID`, columns reordered, extra column | Whole case stopped | ✅ read; the rename is reported |
| Spaces around values, `invoice` in lower case, `y` for the MSME flag | Invoices held | ✅ normalised and reported |
| CRLF line endings, UTF-8 BOM | ✅ | ✅ |
| **Credit note larger than its invoice** | ❌ **total −₹8,19,999** | ✅ held `CREDIT_EXCEEDS_INVOICE`; net never below 0 |
| **`as_of` before the year end** | ❌ **reviewed anyway, wrong** | ✅ stopped with the reason |
| **Corrupt PDF** | ❌ **crash, nothing reviewed** | ✅ reported; that supplier held |
| Scanned (image-only) certificate | ❌ deadlock: verification could never pass | ✅ held `MISSING_CERTIFICATE` with "a readable copy" |
| Blank receipt date, duplicate invoice, unknown supplier, bad payment row | ✅ only those invoices held | ✅ |
| Negative payment | ✅ held `PAYMENT_ROW_INVALID` | ✅ |
| Payment naming an invoice that doesn't exist | ✅ that supplier held (`PAYMENT_UNPLACEABLE`) | ✅ (conservative by design) |
| Payment after `as_of` | ✅ ignored, invoice stays unpaid | ✅ |
| Missing file or required column, missing `tax_rate` | ✅ stopped, names the file | ✅ |
| Email without headers or with a DD/MM date | ✅ reported, still read | ✅ |
| Supplier with no invoices | Sent to investigation (wasted a subagent) | ✅ not investigated |

## 2. Trust: what a model or an attacker can do

| Attack | Guardrail | Status |
|---|---|---|
| Model invents a fact | `record_facts` refuses a quote that is not on the cited page | ✅ tested |
| Model cites **another supplier's** purchase order to get better terms | Cited PDFs must be linked to this supplier in the evidence graph | ✅ fixed today, tested |
| Model drops one of two conflicting POs (seen with DeepSeek) | Every PO document of the supplier must be in its facts | ✅ tested |
| Model records a certificate as missing when it exists (seen with Flash-Lite) | Refused while a readable `UDYAM_` file exists | ✅ tested |
| Model calls something "quarantined" to skip work (seen) | Quarantine needs real injected text in that document | ✅ tested |
| Model asks for payment approval with its own question (seen with DeepSeek) | Instructions forbid it; the payment tool is the only path and TrueForge gates it by name | ✅ instructions; approval gate |
| Model releases without verifying, or with a stale hash | Stage machine plus findings hash; any new fact invalidates the hash | ✅ tested |
| Facts changed **after** the payment was released | The review closes on release; load the case again | ✅ fixed today, tested |
| Release called twice | Idempotent: returns the first release | ✅ tested |
| Instructions to an AI inside a PDF or email | Known patterns quarantine the supplier. Other wordings are not detected, but the model cannot set a status or a figure: it can only record grounded facts, the rules compute, the human approves | ⚠️ partial (see open risks) |
| Path tricks (`../`, absolute paths) in tools or the document viewer | Only files inside the active case are served | ✅ tested |
| ZIP upload: path traversal, ZIP bomb | Paths checked; more than 2,000 files or 200 MB unpacked refused | ✅ |
| Model does arithmetic | It never does: totals come from `compute_review`; the narrative copies `verify_findings` | ✅ by design |

## 3. Mitigated since the first pass
| Risk | Mitigation | Status |
|---|---|---|
| No token on the MCP server: a direct caller could verify then release, bypassing TrueForge's approval | The harness refuses `/mcp` without `Authorization: Bearer $MCP_TOKEN`; TrueForge sends it as the connector's header (stored redacted); in docker compose the harness port is not published at all | ✅ tested (401 without it; a live G2 run with it) |
| One active case per server: two sessions overwrite each other | Loading a new case is refused (409) while a review is in progress; the app asks before resetting; a review idle for 10 minutes no longer blocks | ✅ tested |

## 4. Open risks (not yet mitigated), most serious first

| Risk | What could happen | Mitigation planned |
|---|---|---|
| **Model behaviour we haven't seen** | A new shortcut on an unseen input. Each one we saw became a guard, but only after we saw it | More live runs on the judge set (n ≥ 3); a fallback model ready |
| **Model or gateway outage** | 429s or a gateway error stop subagents. Seen on the free Gemini tier; a run still finished because failed vendors are redone | Retries (6); switch model in one command (`make register MODEL=...`); Haiku 5.5 as the fallback |
| Injection in other wording | A forged email could persuade the model to record a grounded but false objection | Objection must come from the buyer's address; add more patterns; red-team set of injection variants |
| Forged documents | A fake "signed PO" PDF linked to the supplier would be believed | Out of scope (document fraud); the evidence card shows the source so a reviewer sees it |
| Server restart mid-run | State is in memory: the review restarts from `start_case` (slower, still correct) | Persist the run state to the run folder |
| Sandbox and skill | With the skill on, G2 took 48 s and 133K tokens instead of 22–32 s and 28–80K | The default agent `msme-review` runs without the sandbox; `msme-review-skills` shows the skill |
| Scale beyond the base case | Tested to 30 parallel subagents; the limit is 100 suppliers | Batch subagents above 30 |
| Out of scope by rule | GST-inclusive amounts, one PAN with several GSTINs, scanned documents, non-INR | Stated in RUBRIC.md section 6; scanned documents are held, not guessed |

## 5. Where each guardrail lives
- Input: `harness/ingest/normalize.py` (tolerant reading), `harness/ingest/validate.py` (row and case checks),
  `domains/msme_43bh/plugin.py: anomalies()` (row problems and implausible values become holds).
- Facts: `domains/msme_43bh/plugin.py: validate_facts()` and `harness/mcp/server.py: record_facts` (citation
  check, ownership, PO completeness, certificate and quarantine guards).
- Actions: `harness/mcp/server.py` (stage machine, findings hash, closed review), TrueForge
  `require_approval_for_tools: [release_payment_batch]`.
- Upload and documents: `harness/app_api.py`.
