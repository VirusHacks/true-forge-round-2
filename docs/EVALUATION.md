# Evaluation

> Every number here comes from a recorded run (`runs/*.jsonl`, scored by `domains/msme_43bh/score.py` against the
> independent oracle). Failures are reported, not hidden. Credits are read from TrueForge's turn metrics
> (`python -m harness.eval.spend`).

## Baseline v0 (frozen 12 Dec 2026)

Harness v0 = the first end-to-end version (Phase 3). Model for harness runs: **Gemini 3.5 Flash-Lite (free)**.

### Accuracy

| System | G2 (4 invoices) | Base: clean (1,495) | Hard: realistic (600) |
|---|---|---|---|
| No AI: deterministic first pass + rules | 75% | 99.9% (1,493) | **16.7%** (100) |
| L0 single prompt, Gemini Flash-Lite (free) | 25% | — | 0.2% (answered 2 of 600) |
| L0 single prompt, gpt-oss-120b | 100% (no citations) | — | 0% (returned only totals of 0) |
| L0 single prompt, Claude Haiku 5.5 | 100% (cited) | — | no answer: output limit hit at 64K and 32K tokens |
| L0 single prompt, Claude Sonnet 5.5 | 100% | — | not run (cost) |
| **Harness v0**, Flash-Lite | **100%, 5/5 runs** | **100%, 2/2 runs** | **96.0%** (576), 1 run |

### Cost and speed (harness v0)

| Case | Time | Model calls | Input tokens | Subagent threads |
|---|---|---|---|---|
| G2 | 9–57 s | 9–11 | ~31K | 1 |
| Base | 88–95 s | 27–29 | 171–187K | 6 |
| Hard | 736 s | 124 | 3.1M | 11 |

### Known v0 failures on the hard case
- H15: certificate written as prose recorded as "missing" → 20 invoices wrongly held.
- H16: credit days changed by an email exchange not recorded → 4 invoices wrongly disallowed.
- `verify_findings` returned 114K characters; 74 context-pack calls for 30 vendors; 42 `expand` calls.

### Credits used to date
$0.42 (Haiku 5.5 $0.34, gpt-oss-120b $0.05, Sonnet 5.5 $0.03). All harness runs used the free Gemini tier.

## Harness v1 (12 Dec 2026)

v1 adds row-level holds for bad data (judge inputs J1–J3), compact `verify_findings`, cached packs, idempotent
`start_case`, the quarantine and certificate guards, and day-first dates in the CSV tables. Same free model
(Gemini 3.5 Flash-Lite). Raw records: `runs/bench-v1.jsonl`; the hard run is session `01m9mvv3p3a34taebe7d0j51y4`.

| Case | Accuracy | Totals | Time | Model calls | Input tokens | vs v0 |
|---|---|---|---|---|---|---|
| G2 | 100%, 3/3 runs | exact | 27–33 s | 8–9 | 28–32K | same accuracy, faster |
| Base | 100%, 1 run | exact | 234 s | 34 | 605K | **3× the tokens** (bug below) |
| Hard | **100%** (600/600), 1 run | exact | 539 s | 155 | 1.0M | 96% → 100%; tokens 3.1M → 1.0M |

- H15 (prose certificate) and H16 (email amendment) are now right.
- Two hard subagents hit the free tier's daily quota (HTTP 429); the run still finished correctly. One G2 run ended
  with status "error" after writing a correct result.
- **Bug found by the base run:** a repeated `get_context_pack` returned an "already sent" stub. Subagents have
  their own context, so they got the stub and fetched again (each pack 3×). Fixed (the full pack is returned from
  cache) after these runs; base and hard need re-running to measure it.
- The benchmark runner crashed when a stream ended without a pause (empty answer list). Fixed.

### Data fixes found by evaluating the data itself
- Base V12: 26 payments were dated before their goods receipt (generator bug). Base key 40,646,000 → 40,915,000.
  The base run above used the old data and the old key.
- Hard: a decoy email ("minor burrs … will revert") could be read as an objection; rewritten. Key unchanged.
- Checks now in `tests/test_data_integrity.py` (plausibility, document round trip, no leakage) over every case.

### Judge-style set (`cases/judge`, 12 cases)
Built from the golden samples by the edits a judge can make in six minutes (`generator judge`; see
`cases/judge/README.md`). Oracle answers where the edit is a card change; hand answers from the rubric where the
judge edits the files (blank cell, duplicated row, unknown vendor).

| Without a model (first pass + rules) | Result |
|---|---|
| 11 cases | 100%, totals exact |
| J05 (objection email) | flagged for the model, as intended |

This set found a real bug before any judge did: `05/03/2027` typed into `grn.csv` was treated as a missing date
and the invoice held. CSV dates are now read day first, like the documents.

## Harness v2: speed (12 Dec 2026)

**Where v1's time went (hard, 539 s):** 30 subagents started in parallel at 16 s, but the free Gemini tier queued
them (about 60 s per model call); then a 150 s tail where `record_facts` accepted a citation that
`verify_findings` refused, so the main thread respawned one subagent at a time (H11 four times).

**Changes:** `record_facts` runs verify's citation check before accepting; redo all pending vendors at once; one
subagent per flagged vendor in parallel; the approval must go through `release_payment_batch` (one model asked
with its own question instead); a guard so no purchase order in the documents can be dropped (one model kept one
of V47's two conflicting POs: 15 invoices wrongly allowed). Model: a fast paid model through the TrueFoundry
gateway instead of the free Gemini tier.

**Model choice (G2, one run each, all 100%):** DeepSeek V4.1 Flash 22 s · Claude Haiku 5.5 29 s · GLM 5.3 Flash
52 s · gpt-oss-120b 97 s (stopped before the approval step). Chosen: **DeepSeek V4.1 Flash**.

| Case | Accuracy | Time | Model calls | Input tokens | v1 time |
|---|---|---|---|---|---|
| Base | **100%, 2/2 runs** (final harness), totals exact, approval used | 42–44 s | 31 | 173K | 234 s |
| Hard | **100%**, 1 run (before the last two guards), totals exact, approval used | 94 s | 122 | 704K | 539 s |

Earlier v2 base runs: 100% but no approval step (fixed); 99% (V47 dropped PO, fixed with the guard).
Credits: $0.71 in total so far (all v2 runs and model trials: about $0.25).

## v3: judge set live (12 Dec 2026)

After the break-it guardrails, the bearer token and the s.16 memo. DeepSeek V4.1 Flash, approvals by policy.
Raw records: `runs/bench-v3-judge.jsonl`.

| Cases | Runs | Correct (every invoice and exact totals) | Approval step used | Median time (max) | Median input tokens |
|---|---|---|---|---|---|
| G1, G3 and the 12 judge-style cases J01–J12 | 14 (one each) | **14 of 14** | 14 of 14 | 16 s (44 s, G3) | 38K |

One run each: this shows breadth, not repeatability. Next: n = 3 on the cases we expect judges to build.
Credits to date: $0.83.

## v4 & v5: production hardening, red-team, generality and scale (12 Dec 2026 — no-model verification)

No additional paid model calls were run during v4/v5 hardening (total gateway spend remains $0.83). Every invariant
below is verified deterministically in CI (**635 / 635 tests passing**, `uv run ruff check .` clean):

| Verification suite | Result | What it proves |
|---|---|---|
| Oracle agreement (`tests/test_oracle_agreement.py`) | **405 / 405** | `rules.py` and zero-shared-code `oracle.py` agree across randomized cards + post-`as_of` CN & same-date amendment edges |
| Oracle mutation (`tests/test_mutation.py`) | **10 / 10 bugs caught** | 10 planted legal/arithmetic rule bugs are each caught by the independent oracle |
| Red-team trust (`tests/test_redteam.py`) | **17 / 17** | Parenthesis grounding bypass closed, cross-supplier PDF/email blocked, forged supplier objection & same-sender raise+remove blocked, 10/10 injection phrasings caught (0 false positives on G1/G2/base/hard), path traversal blocked |
| Break-it & judge anomalies (`tests/test_breakit.py`, `tests/test_app_api.py`) | **40+ probes passing** | Column aliases, clean stop on missing unaliased column, flat ZIP upload, US slash dates in GRN & ledger, duplicate payments, wrong-vendor refs, renamed PDFs, credit > invoice |
| Domain generality (`tests/test_domain_generality.py`) | **3 / 3** | Formal `DomainPlugin` contract runs a second domain (**Trade Finance LC Discrepancy, UCP 600**) end-to-end through `harness/` with zero harness edits and zero MSME leaks |
| Graph exactness & ceiling scale (`tests/test_graph_engineering.py`, `tests/test_scale_and_recovery.py`) | **9 / 9** | Rarest-trigram prefilter matches brute-force graph 100% across G1–G3 and `base` (>95% skip); 100 vendors / 2,000 invoices / 700 docs builds sub-second (>97% skip); oversized 60-invoice + 16K-char PO pack preserves signatures, objection email & Gaps; parallel subagent `record_facts` thread-safe; mid-review server restart restores cleanly from `checkpoint.json` |

**Next (live model runs, user-triggered):** `n = 3` repeatability on `G1–G3`, `J01–J12`, `base`, and `hard` on v5, a 3-model comparison table (DeepSeek V4.1 Flash, Claude Haiku 5.5, GLM 5.3 Flash), and a held-out `hard-2` set.

## v5: live regression of the hardened harness (12 Dec 2026, evening)

The v4/v5 hardening (made in another harness, reviewed here) run live on DeepSeek V4.1 Flash. Raw records:
`runs/bench-v5.jsonl` (all 17 cases) and `runs/bench-v5b.jsonl` (re-runs after the fixes below). Tables from
`python -m harness.eval.report`, which re-scores every run from its saved `result.json`.

| Run | Cases | Exact | Unsafe errors | Approval used | Median time | Median input tokens |
|---|---|---|---|---|---|---|
| v5, all cases once | 17 | **17 of 17** | 0 | 17 of 17 | small cases 18 s; base 78 s; hard 178 s | 37K small; base 248K; hard 727K |
| after fixes: J07, J08 | 2 | 2 of 2 | 0 | 2 of 2 | 31–33 s (were 49–52 s) | 54–58K |
| after fixes: base | 3 | 2 of 3 (the first, before the PO-as-amendment guard, had 15 unsafe errors) | 15 → 0 | 3 of 3 | 43–47 s (was 78 s) | 213–219K |

What the live runs found, and the fixes (commit f9bc458):
- `expand` crashed on a page past the end (pre-existing). Now answered with the page count.
- J07/J08 subagents opened other suppliers' emails and guessed file names (24 `expand` calls). Each pack now ends
  with the complete list of the supplier's documents.
- **A new model shortcut on base V47:** the second conflicting signed PO was recorded as an "amendment", which
  resolved the conflict (15 invoices allowed instead of held: unsafe). A PO document cited as an amendment is now
  refused; two base runs after the fix: 2 of 2 exact.
- Hard took 178 s against 94 s with fewer model calls (115 vs 122), so the difference is gateway latency, not
  the harness. To be confirmed with n = 3 in the release tier.

Credits to date: $1.19.

## v6: release tier and model comparison (12 Dec 2026, night)

After the v6 upgrades: evidence rules in every pack (subagents get no instructions of their own), typed
`record_facts`, `isError` on refusals, the lineage graph and `trace_figure`. All runs live through TrueForge.
Raw records: `runs/release-v6.jsonl` (DeepSeek, every case ×3) and `runs/models-v6.jsonl` (each Claude model ×1).
Tables from `python -m harness.eval.report runs/release-v6.jsonl runs/models-v6.jsonl`.

**Score: 102 of 102 runs exact** (every invoice and both totals), **0 unsafe errors**, approval used in all 102.

| Model (TrueFoundry gateway) | Cases | Runs | Exact | Unsafe | Median time | Median input tokens | Median cost per run |
|---|---|---|---|---|---|---|---|
| **DeepSeek V4.1 Flash** (default) | 15 small × 3 | 45 | **45 of 45** (pass^3 on all 15) | 0 | 21 s (samples 36 s) | 41K | $0.004 |
| | base × 3 | 3 | 3 of 3 | 0 | 53 s | 193K | $0.018 |
| | hard × 3 | 3 | 3 of 3 | 0 | 108 s | 883K | $0.076 |
| **Claude Haiku 5.5** | 15 small | 15 | 15 of 15 | 0 | 14 s (samples 29 s) | 77K | $0.009 |
| | base / hard | 2 | 2 of 2 | 0 | 43 s / 93 s | 266K / 1.23M | $0.035 / $0.16 |
| **Claude Sonnet 5.5** | 15 small | 15 | 15 of 15 | 0 | 16 s (samples 25 s) | 100K | $0.22 |
| | base / hard | 2 | 2 of 2 | 0 | 38 s / 86 s | 249K / 1.09M | $0.60 / $2.65 |
| **Claude Opus 5.5** | 15 small | 15 | 15 of 15 | 0 | 16 s (samples 32 s) | 60K | $0.27 |
| | base / hard | 2 | 2 of 2 | 0 | 48 s / 127 s | 242K / 1.03M | $1.17 / $5.32 |

Planted hard-case categories, all runs: objection flips 36/36, late objections 18/18, unresolved objections 12/12,
decoys 60/60, email amendments 240/240, unconfirmed email amendments 120/120, certificate history tables
3,120/3,120, reference styles 2,400/2,400.

**What it shows:** the harness, not the model, carries the accuracy: four models from three providers are exact on
every case. The cheapest is exact on every repeat. DeepSeek stays the default (most evidence, lowest cost);
Haiku 5.5 is the fallback (a different provider, slightly faster, still pennies). Sonnet and Opus add cost (Opus is
about 70× DeepSeek on the hard case) for no accuracy gain on these suites.

Credits to date: $20.27 of $50 (Opus $11.52, Sonnet $6.60, DeepSeek $1.34, Haiku $0.73, other trials $0.08).

## v7: random judge-style inputs (13 Dec 2026)

`make rehearse SEED=n` builds a normal and a hard input the way RUBRIC.md tells a judge to, with answers from the
independent oracle (card edits) or the rubric's hold rule (file edits). Seeds 1–6 were run live on DeepSeek V4.1
Flash with the v7 build (Form MSME-1 as a second approval-gated action). Raw records: `runs/rehearse-v7.jsonl`.

**12 of 12 exact, 0 unsafe errors, both approvals used in all 12** (payment batch and MSME-1 filing). Median 22 s,
13–28 s each, 42–105K input tokens.

| Inputs | Edits |
|---|---|
| Normal (6) | certificate category changed (3); payments split; a PO unsigned and a payment moved; a receipt moved; spreadsheet re-saves (Indian commas, a renamed column) |
| Hard (6) | objection emails within 15 days, rectified (2) and never rectified (1); a blank receipt date; a duplicated invoice; an invoice booked to an unknown supplier |

Without a model, the simulator's inputs were checked over 20 seeds (`tests/test_rehearse.py`): every invoice of a
supplier the first pass does not flag matches the answer key, and every miss belongs to a supplier sent to the model.

A final confirmation run on the v7 build was stopped after 2 cases (both exact) to stay within the day's credit
budget. Credits to date: $20.38 of $50.

## v8: held-out `hard-2` (13 Dec 2026, no model)

`cases/hard-2/` was written outside our generator (by a separate coding agent, disclosed): 9 suppliers, 12 invoices,
21 PDFs, 10 emails in ordinary office English. The independent oracle reproduces its answer key (disallowed
₹6,10,000, tax effect ₹1,53,525) and `validate_case` accepts it.

**What it found.** The first pass's email triage only sent an email to the model if it used our generator's words
("rejected", "defective") and named an invoice. On hard-2 that left three suppliers unflagged, so their answers came
from the rules alone and were wrong with no warning: a human-worded inspection hold (H2V01), a credit period changed
by email (H2V02) and an objection naming only the purchase order (H2V09); ₹10,10,000 disallowed that should not be.

**Fix.** Triage now fails safe: an email is skipped only if it is routine and has no objection or credit-terms words;
otherwise the supplier goes to the model with the email named (`OBJECTION_CANDIDATE`, `TERMS_CANDIDATE`,
`CORRESPONDENCE`). A certificate with a classification history is flagged (`CERTIFICATE_HISTORY`).

| | Suppliers flagged on hard-2 | Unflagged suppliers with a wrong answer |
|---|---|---|
| Before | 5 of 9 | 3 (H2V01, H2V02, H2V09) |
| After | 8 of 9 | 0 |

Flagged counts on every other case are unchanged (G1 0, G2 1, G3 2, base 6, hard 30, J01–J12), so normal cases cost
nothing more. Without a model the harness cannot finish hard-2: two certificates are unreadable by the first pass, and
`verify_findings` refuses until they are recorded, so no figure leaves it. Tests: `tests/test_triage.py`.

The same review fixed three more problems found by reading code, none seen live: the objection-sender check now judges
the sender's domain; a second `release_payment_batch` no longer writes a second ledger row; two reviews started in
the same second no longer share a run folder. 673 tests pass.

**Live (DeepSeek V4.1 Flash, one run):** 12 of 12 exact, totals exact, citations 12/12, 0 unsafe; both approvals used
(payment batch and MSME-1). 26 s, 34 model calls, 8 subagents, 194K input tokens, $0.03. Raw record:
`runs/hard2-v8.jsonl`.

## v9: the ladder on one model (13 Dec 2026)

Four rungs, same model (DeepSeek V4.1 Flash), same rulebook, same scorer
(`python -m harness.eval.ladder samples/G2 hard-2 hard`; raw answers in `runs/l0/`, `runs/l1/`; batch log in
[RUNS.md](RUNS.md)). Rung 3 is new: `harness/eval/bare.py` gives a TrueForge agent its own subagents and a plain
file reader, and none of our harness.

Model for rungs 2–4: `truefoundry/deepseek-v4-1-flash`. Correct = right status and amount; unsafe = a definite answer that is wrong (silent error); held = sent to a person, not answered; cited = share of answers that point to a file, page or row.

| Case | Rung | Correct | Totals | Unsafe | Held | Cited | Time | Cost |
|---|---|---|---|---|---|---|---|---|
| samples/G2 | 1 No AI | 3 of 4 | wrong | 1 | 0 | 100% |  | $0.000 |
| samples/G2 | 2 Pure AI (one prompt) | 4 of 4 | exact | 0 | 0 | 0% | 10 s | $0.003 |
| samples/G2 | 3 TrueForge only | 4 of 4 | exact | 0 | 0 | 0% | 20 s | $0.007 |
| samples/G2 | 4 Full harness | 4 of 4 (3 of 3 runs exact) | exact | 0 | 0 | 100% | 38 s | $0.006 |
| hard-2 | 1 No AI | 7 of 12 | wrong | 3 | 2 | 100% |  | $0.000 |
| hard-2 | 2 Pure AI (one prompt) | 12 of 12 | exact | 0 | 0 | 0% | 10 s | $0.004 |
| hard-2 | 3 TrueForge only | 11 of 12 | wrong | 1 | 0 | 0% | 30 s | $0.010 |
| hard-2 | 4 Full harness | 12 of 12 (1 of 1 runs exact) | exact | 0 | 0 | 100% | 26 s | $0.028 |
| hard | 1 No AI | 100 of 600 | wrong | 2 | 498 | 100% |  | $0.000 |
| hard | 2 Pure AI (one prompt) | 0 of 600 | wrong | 0 | 0 | 0% | 75 s | $0.033 |
| hard | 3 TrueForge only | 0 of 600 [error] | wrong | 0 | 0 | 0% | 321 s | $0.327 |
| hard | 4 Full harness | 600 of 600 (3 of 3 runs exact) | exact | 0 | 0 | 100% | 105 s | $0.075 |

What it shows:
- **Small cases do not need a harness to get the numbers right.** One prompt is exact on G2 and hard-2, and cheaper.
  What it cannot do is show where any figure came from (0% cited), which the brief requires.
- **TrueForge alone slips on arithmetic.** On hard-2 it got the reasoning right but disallowed ₹1,50,000 on GSC-02
  instead of ₹1,00,000 (a partial payment), with no warning: a silent error of ₹50,000. In our harness every rupee
  comes from code.
- **At 600 invoices both plain approaches fail completely.** One prompt (148K input tokens) ran out of output at
  32K tokens; with 64K and our 128K context setting TrueForge compressed the prompt and the model said it had no
  data; with the full context it wrote 25K tokens of analysis and stopped before the answer. TrueForge alone read
  3.1M tokens for 5 minutes and hit the same 60-step limit our agent has, with no answer ($0.33). The harness is exact
  in 105 s for $0.075.
- **No AI is safe but useless on real evidence:** it holds 498 of 600 invoices for a person.

## v10: ten models, and two guards from their mistakes (13 Dec 2026)

Six more models on the same 17 cases (G2 first; the rest only if G2 was exact for under $0.05). Full table, times and
costs: [RUNS.md](RUNS.md). Every model gets the answers right through the harness; they differ in speed (a small case
takes 15–90 s, the 600-invoice case 1.5–21 minutes) and cost ($0.12–$0.78 for all 17 on the open-weight models).

Two silent errors, the first since v6, both from cheap models and both now refused by `record_facts`:
- MiniMax M3.1 Flash on G3 recorded a supplier as clean although the scanner had found instructions to an AI in its
  invoice (₹2,00,000 disallowed on poisoned evidence). Guard: such a document must be quarantined. After it, 3 of 3
  exact; in one run the first record was refused and the model corrected it.
- gpt-oss-120b on hard H15 cited the supplier's "we agree to 45 days" yet recorded the amendment as not agreed
  (₹1,09,000 wrongly disallowed). Guard: an unagreed amendment citing emails from both sides is refused.
Each guard was checked against every saved run: it refuses only the bad record (1 of 5,203 and 1 of 11).

gpt-oss-120b reached the approvals in only 8 of 17 runs (it often stops after verifying). Kimi K3 cost $0.26 for one
small case and was not run further. DeepSeek V4.1 Flash stays the default; GLM 5.3 Flash is the second open-weight
option; Haiku 5.5 the fallback.

## v11: model routing, measured per call (13–14 Dec 2026)

**TrueFoundry's gateway router** (`msme-review-router`: simple → DeepSeek V4.1 Flash, medium → Haiku 5.5, hard →
Sonnet 5.5) works through TrueForge 0.189.0 although TrueForge reports its own auto routing as not supported. A logging
relay in front of the gateway recorded its routing header and cost for every call: with our instructions **24 of 24
calls went to Sonnet**. Replaying a captured request part by part showed why: the classifier routes on the task's
wording (the same 4,200-token request goes to DeepSeek when it asks "Say ok."), and an agent loop always carries a
multi-step task. One-step wording moved most subagent calls to DeepSeek, but the main agent's long late steps stayed on
Sonnet (96% of the cost). Accuracy was never affected (5 of 5 exact); cost was 18–50× DeepSeek alone.

**Our own router** (`harness/router`): TrueForge sees one model, `harness/harness-router`; every call still goes
through TrueForge. For each call the router asks the harness how hard the entity is (first-pass flags weighted in
`domain.yaml`), applies a calibration computed from our own runs (`make calibrate`: the cheapest ladder model with
every run exact and 0 unsafe in that difficulty band, current build only, a harder band never cheaper), steps up only
on evidence (a refused fact in that thread, context size, a provider error), and logs the decision with what the
gateway served and charged. The audit pack shows which model did each step.

Full test set (18 cases): **18 of 18 exact, 0 unsafe, $0.193**, the same cost as fixed DeepSeek ($0.195), all 334
calls on DeepSeek as calibrated. The first full run found a real bug: TrueForge passes a refused tool result on as
`{"error": [...]}`, which the router did not count, so a retry on hard-2 would not have stepped up (DeepSeek recovered
on its own and the case was exact). Fixed, tested with the exact string, and re-run. The no-AI baseline tool also
stopped crashing on cases with row problems (it now applies the same holds as the harness).

The fixed-DeepSeek times above come from the 12 Dec (v6) runs; the router's shorter times are not a routing effect.

