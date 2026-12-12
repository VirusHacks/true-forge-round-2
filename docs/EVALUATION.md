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
