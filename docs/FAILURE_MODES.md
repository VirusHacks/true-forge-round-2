# Where it breaks: failure modes, guardrails and open risks

> We attacked our own prototype the way a judge, a spreadsheet or a bad actor would, before anyone else could.
> Every "tested" row is a test in `tests/test_breakit.py`, `tests/test_redteam.py`, `tests/test_mutation.py`,
> `tests/test_graph_engineering.py`, `tests/test_app_api.py`, `tests/test_judge_anomalies.py`,
> `tests/test_judge_set.py` or `tests/test_mcp_workflow.py`. The rule we hold ourselves to: **the right answer, or a named hold that says
> what would resolve it. Never a silent wrong figure, a negative total or a crash.**

## 1. Live run: what a judge's edited case can do to us

Probes edit a fresh copy of the G1 sample (truth: ₹1,80,000 disallowed) and run the harness without a model.

| Judge or spreadsheet edit | Before (12 Dec, morning) | Now |
|---|---|---|
| Amount typed `2,40,000`, `₹240000`, `240000.00` | Invoice held (`INVALID_ROW`) | ✅ read as 240000 |
| Date typed `10-Mar-2027`, `Mar 10, 2027`, `2027/03/10`, `10.03.27` | Invoice held | ✅ read (day first) |
| **US date `3/10/2027` in `grn.csv` or `ledger.csv` (Mac Excel)** | ❌ **read as 3 Oct, ₹0, no warning** | ✅ held `IMPLAUSIBLE_DATE` for receipt, invoice, or slash-formatted payment > `as_of` |
| Column renamed (`Vendor ID`, `Invoice No`, `Supplier ID`, `Receipt Date`), reordered, extra column | Whole case stopped | ✅ matched via aliases; rename reported |
| Unaliased missing required column (e.g. `foo_col`) | ❌ `KeyError` crash during cross-table checks | ✅ stops cleanly before review, names file & missing column |
| Flat ZIP upload (files at ZIP root) or back-to-back uploads in same second | ❌ HTTP 500 (`shutil.move` onto self) or dir collision | ✅ staged in `_raw` + UUID suffix; flat & nested ZIPs both work |
| Duplicate payment row (same `doc_no` or same `(vendor, date, amount, ref)`) | ❌ silent double-counting or overwritten payment date | ✅ keyed by unique `entry_id`; vendor held `DUPLICATE_PAYMENT` |
| Payment or credit note referencing another known vendor's invoice | ❌ silently misapplied or ignored | ✅ held `PAYMENT_WRONG_VENDOR` |
| Credit note dated after `as_of` | ❌ engine applied it while oracle ignored it | ✅ ignored with warning (engine & oracle aligned) |
| Two signed amendments on the same effective date | ❌ last-one-wins tie | ✅ held `CONFLICTING_TERMS` (engine & oracle aligned) |
| Renamed PDF (no `UDYAM_`/`PO_`/`AMEND_` prefix, e.g. `V01_cert.pdf`) | ❌ invisible to pack & extractor | ✅ classified by content regex, extracted, and guarded |
| Shared PDF referencing two suppliers | ❌ linked silently without warning | ✅ tagged `[SHARED with ...]` in context pack & audited in `graph.stats()` |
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
| Model invents a fact (including parenthesised fake labels like `"(not found)"`) | `record_facts` refuses any quote not present verbatim on the cited page; quarantine citations quote the real matched injection snippet | ✅ hardened, tested (`test_redteam.py`) |
| Model cites **another supplier's** PDF **or email** | Both `documents/` and `correspondence/` must be linked to this supplier in the evidence graph | ✅ hardened, tested (`test_redteam.py`) |
| Forged supplier email claiming an objection, or same-sender raise+remove | `cite_raised` must come from the buyer (not the supplier), judged by the sender's **domain** (a buyer's `quality@` mailbox is not mistaken for a supplier named "... Quality Tools"); `cite_raised` and `cite_removed` cannot share a sender | ✅ hardened, tested (`test_redteam.py`, `test_triage.py`) |
| Model drops one of two conflicting POs (seen with DeepSeek) | Every PO document of the supplier (by prefix or content) must be in its facts | ✅ tested |
| Model records a certificate as missing when it exists (seen with Flash-Lite) | Refused while a readable Udyam certificate (by prefix or content) exists | ✅ tested |
| Model calls something "quarantined" to skip work (seen) | Quarantine needs real injected text in that document | ✅ tested |
| Model ignores injected instructions and records the supplier as clean (MiniMax M3.1 Flash on G3: invoice H1 disallowed ₹2,00,000 on a poisoned invoice) | When the deterministic scanner finds instructions to an AI in one of the supplier's documents, `record_facts` refuses facts without the quarantine. Checked against 5,203 saved supplier records: it refuses only that one | ✅ tested (`test_triage.py`) |
| Model asks for payment approval with its own question (seen with DeepSeek) | Instructions forbid it; `release_payment_batch` carries both the Clause 22 Tax-Audit Schedule and payment plan so approval is always substantive even at ₹0 unpaid | ✅ instructions; approval gate |
| Model releases without verifying, or with a stale hash | Stage machine plus findings hash; any new fact invalidates the hash | ✅ tested |
| Facts changed **after** the payment was released | The review closes on release; load the case again | ✅ tested |
| Release called twice | Idempotent: a second call returns the first release and writes no second ledger row (until 13 Dec it wrote two; the old test missed it because both calls fell in one second) | ✅ tested (ledger rows counted) |
| Instructions to an AI inside a PDF or email | Broadened `INJECTION` regex catches compliance/audit overrides, system prompts, automated reviewer overrides, and `classify/mark ... as allowed` (10/10 red-team variants, 0 false positives across G1/G2/base/hard); plus buyer-sender check and deterministic rule engine | ✅ tested (`test_redteam.py`) |
| Silent bug in the deterministic rules engine | Independent zero-shared-code oracle (`domains/msme_43bh/oracle/`); 10-bug mutation suite proves 10/10 planted bugs are caught | ✅ tested (`test_mutation.py`) |
| Path tricks (`../`, absolute paths) in tools or the document viewer | Only files inside the active case are served | ✅ tested |
| ZIP upload: path traversal, ZIP bomb | Paths checked; more than 2,000 files or 200 MB unpacked refused | ✅ |
| Model does arithmetic | It never does: totals come from `compute_review`; the narrative copies `verify_findings` | ✅ by design |

## 3. Mitigated since the first pass
| Risk | Mitigation | Status |
|---|---|---|
| No token on the MCP server: a direct caller could verify then release, bypassing TrueForge's approval | The harness refuses `/mcp` without `Authorization: Bearer $MCP_TOKEN`; TrueForge sends it as the connector's header (stored redacted); in docker compose the harness port is not published at all | ✅ tested (401 without it; a live G2 run with it) |
| One active case per server: two sessions overwrite each other | Loading a new case is refused (409) while a review is in progress; the app asks before resetting; a review idle for 10 minutes no longer blocks | ✅ tested |
| Server restart mid-run loses recorded subagent facts | Atomic `checkpoint.json` persisted on every transition (`harness/state.py`); `Run.restore(run_dir)` reloads case & replays recorded facts; `threading.RLock` guards parallel subagent writes | ✅ tested (`test_scale_and_recovery.py`) |
| **Subagents never saw the evidence rules** (live session: subagents get 0 tokens of our instructions) | The domain's rulebook (`skills/msme-rulebook/SKILL.md`, one source) ends every context pack | ✅ tested; live smoke and release tier |
| A conflicting signed PO recorded as an "amendment" (seen live, base V47: 15 invoices allowed instead of held) | A purchase-order document cited as an amendment is refused | ✅ tested |
| `expand` crashed on a page past the end; subagents guessed file names (24 reads) | Page-range message; each pack ends with the supplier's complete document list | ✅ tested; J07/J08 back to 2 reads |
| Refusals looked like successes to TrueForge and the model | Every refusal or rejection returns `isError: true`; `record_facts` takes a typed object (domain `FactsModel` as the MCP input schema) | ✅ tested |
| Filing without a person, or filing stale findings | Form MSME-1 goes through `file_return`, approval-gated by name, covered by the findings hash, idempotent; the read-only watch agent cannot call it | ✅ tested |
| **Triage skipped evidence it could not name** (held-out `hard-2`: human-worded objections, PO-only objections and an email-only change of credit terms were never sent to the model; 3 silent wrong answers, ₹10,10,000) | Fail-safe email triage: an email is skipped only if it is routine (payment follow-up, dispatch, statement of account, GRN posted) and has no objection or credit-terms words; otherwise the supplier goes to the model with the email named. A certificate listing several years or classifications is flagged (`CERTIFICATE_HISTORY`) | ✅ tested (`test_triage.py`); flagged counts on every other case unchanged |
| An amendment agreed by email recorded as "not agreed" (gpt-oss-120b on hard H15: the supplier's "we agree to 45 days" was cited, yet 30 days applied; 1 invoice wrongly disallowed, ₹1,09,000) | `record_facts` refuses an unagreed amendment that cites emails from both the buyer and the supplier; the model must set it agreed or cite only the proposal. Checked against every saved run: it refuses only that one record | ✅ tested (`test_triage.py`) |
| Two reviews of one case started in the same second shared a run folder and action ledger | A clashing run folder gets a numeric suffix | ✅ tested (full suite) |
| Large vendor pack slices off Correspondence or Gaps | Priority-ordered section budgeting with head+tail excerpting keeps Master, top Correspondence, and Gaps intact while pointing to `expand(doc_id, page)` | ✅ tested (`test_scale_and_recovery.py`) |
| Graph construction slowdown at rubric ceiling (100 vendors, 700 docs) | Single-pass parallel PDF ingestion (`ingest_case`) + rarest-trigram prefiltered `EvidenceGraph` (>97% regex skip rate) + lazy O(1) `CaseData.index()` | ✅ tested (`test_scale_and_recovery.py`, `test_graph_engineering.py`) |

## 4. Open risks (not yet mitigated), most serious first

| Risk | What could happen | Mitigation planned |
|---|---|---|
| **Model behaviour we haven't seen** | A new shortcut on an unseen input. Each one we saw became a guard, but only after we saw it | More live runs on the judge set (n ≥ 3); a fallback model ready |
| **Model or gateway outage** | 429s or a gateway error stop subagents. Seen on the free Gemini tier; a run still finished because failed vendors are redone | Retries (6); switch model in one command (`make register MODEL=...`); Haiku 5.5 as the fallback |
| Subtle prompt injection in completely novel phrasing | Could attempt to bias extraction on a supplier | Guarded in depth: broadened regex + buyer-sender check + verbatim grounding + entity ownership + deterministic rules + human approval |
| Forged documents | A fake "signed PO" PDF linked to the supplier would be believed | Out of scope (document fraud); the evidence card shows the source so a reviewer sees it |
| Sandbox and skill | With the skill on, G2 took 48 s and 133K tokens instead of 22–32 s and 28–80K | The default agent `msme-review` runs without the sandbox; `msme-review-skills` shows the skill |
| Scale beyond the base case | Tested to 30 parallel subagents; the limit is 100 suppliers | Batch subagents above 30 |
| Out of scope by rule | GST-inclusive amounts, one PAN with several GSTINs, scanned documents, non-INR | Stated in RUBRIC.md section 6; scanned documents are held, not guessed |

## 5. Where each guardrail lives
- Input: `harness/ingest/normalize.py` (tolerant reading & slash-date tracking), `harness/ingest/validate.py` (`ingest_case` single-pass parallel PDF + CSV validation), `harness/ingest/reader.py` (`CaseData.index()` lazy O(1) table indexes),
  `domains/msme_43bh/plugin.py: anomalies()` (row problems, duplicate payments, wrong-vendor refs, and implausible dates become holds).
- Plugin boundary: `harness/plugin_api.py` (`DomainPlugin` protocol, `validate_domain_spec`, `validate_plugin`; proven domain-agnostic by `tests/test_domain_generality.py` on a Trade Finance LC domain).
- Evidence graph & context: `harness/graph/store.py` (rarest-trigram prefiltered SQLite graph, batched inserts, `links(doc_id)` index, shared-doc detection, auditable link reasons), `harness/context/pack.py` (O(entity) indexed lookups, content-based PDF classification, priority-ordered section budgeting with head+tail excerpting, `[SHARED]` warnings, context receipts).
- Resilience & concurrency: `harness/state.py` (atomic `checkpoint.json` + `Run.restore` crash recovery), `harness/mcp/server.py` (`threading.RLock` around parallel subagent writes, stage machine, findings hash, closed review), `harness/app_api.py` (`GET /api/health`, flat/nested ZIP staging, ZIP-bomb & path-traversal checks).
- Facts & verification: `harness/verify/grounding.py` (strict verbatim quote check, findings hash), `domains/msme_43bh/plugin.py: validate_facts()` (document & email ownership, buyer-sender check, PO completeness, certificate and quarantine guards).
- Deterministic rules & oracle: `domains/msme_43bh/rules.py` verified against zero-shared-code `domains/msme_43bh/oracle/oracle.py` (`tests/test_oracle_agreement.py` + 10-bug `tests/test_mutation.py`).
- Actions & TrueForge agents: `harness/mcp/server.py` (stage machine, findings hash, Clause 22 schedule in approval, closed review), `agent/register.py` (`msme-review`, `msme-review-skills`, read-only `msme-due-watch`, selective `--deferred` preloading, `require_approval_for_tools: [release_payment_batch]`).
- Upload and documents: `harness/app_api.py` (flat/nested ZIP staging, ZIP-bomb & path-traversal checks).
