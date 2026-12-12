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
