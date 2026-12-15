# Model routing: the router we built, and why

> Architecture and measured performance of the harness's signal-based model router.
> Code: [`harness/router/`](../harness/router/) · Config: [`config/router.yaml`](../config/router.yaml) and
> `routing:` in [`domains/msme_43bh/domain.yaml`](../domains/msme_43bh/domain.yaml) · Results: [RUNS.md](RUNS.md)
> and [EVALUATION.md](EVALUATION.md). The default agent (`msme-review`) runs on fixed `DeepSeek V4.1 Flash`; the
> router runs as a separate agent, `msme-review-graph-routed`.

## 1. Why we built our own

We wanted each model call to go to the cheapest model that can do it reliably. Three options:

| Option | What we found |
|---|---|
| **TrueForge's own auto routing** | TrueForge 0.189.0 reports the capability as `not_supported` |
| **TrueFoundry's gateway router** (virtual model `msme-review-router`: simple → DeepSeek V4.1 Flash, medium → Haiku 5.5, hard → Sonnet 5.5) | It works through TrueForge, and accuracy was never affected (5 of 5 exact). But it routes on the **wording** of each request. We put a logging relay in front of the gateway and read its routing header: with our instructions, **24 of 24 calls went to Sonnet**. Replaying one captured request part by part, the same 4,200-token request went to DeepSeek when it asked "Say ok." and to Sonnet when it carried our task. Every call in an agent loop carries a multi-step task. With one-line wording, most subagent calls moved to DeepSeek, but the main agent's long late steps stayed on Sonnet (96% of the cost): **$0.17–$0.50 per case, 18–50× DeepSeek alone** |
| **Our router** | Routes on what the harness has measured about each supplier and on what has actually gone wrong in the thread. **18 of 18 exact at the same cost as fixed DeepSeek** |

The gateway router is not wrong; it is a general classifier, and it cannot see what our harness knows: which supplier
a subagent is working on, how hard that supplier's evidence is, and whether the harness has just refused a fact.

## 2. Where it sits

```
TrueForge (the agent loop, approvals, the session)
   │  every model call, as model "harness/harness-router"
   ▼
Our router (harness/router/server.py, 127.0.0.1:8780)
   │  1. asks the harness how hard this call's supplier is   ──▶ harness app API /api/difficulty
   │  2. picks a model from the ladder (policy.decide)
   │  3. forwards the call, streams the reply back
   │  4. logs the decision, the model the gateway served and what it charged
   ▼
TrueFoundry gateway ──▶ DeepSeek V4.1 Flash · Claude Haiku 5.5 · Claude Sonnet 5.5
```

TrueForge sees one model. Every call still goes through TrueForge and through the gateway, so the brief's rule (every
model call through TrueForge) still holds, and TrueForge's own cost figures match the gateway's exactly.

## 3. How it decides

The decision is a pure function (`policy.decide`): the same request and the same harness state give the same route.
Nothing in it names a supplier, a case or a model; those come from config and calibration.

**1. Which thread is calling.** A request that offers the `create_sub_agent` tool comes from the main (orchestrating)
thread; anything else comes from a subagent. A subagent's supplier is the supplier id named in its task text.

**2. How hard that supplier is.** The harness's deterministic first pass flags what makes a supplier hard: an
objection email to read, a terms document, an unreadable field, a possible injection, a certificate history. Each flag
has a weight in the domain's `routing:` section, and the flags combine as a noisy-or, so each extra flag adds less:

```
difficulty = 1 − ∏ (1 − weight of each flag)
band       = 0 below 0.34, 1 from 0.34, 2 from 0.67
```

For example, a supplier with an objection candidate (0.45) and correspondence (0.15) scores 1 − 0.55 × 0.85 = 0.53,
band 1. The weights are ours and set by hand; they are in config, not in code, so another domain pack sets its own.

**3. The starting model for that band** comes from calibration (section 4), not from a rule.

**4. Moving up the ladder, only on evidence:**

| Signal | Step |
|---|---|
| A tool result in this thread that the harness refused (a fact it rejected), counted from the conversation | Up one per refusal, at most two (`max_escalation`) |
| The conversation is near the model's context limit | Up until it fits |
| The provider returns 429 or a 5xx | The relay retries the same call on the next model up |

The ladder, cheapest first, is in `config/router.yaml`: DeepSeek V4.1 Flash, Claude Haiku 5.5, Claude Sonnet 5.5.

## 4. Calibration: the starting model comes from our own runs

`make calibrate` (`harness/router/calibrate.py`) reads our benchmark runs, works out each run's difficulty band, and
for each band picks **the cheapest model whose every run was exact with no unsafe error**, given at least three runs.
Two rules keep it honest:

- **Current build only** (`since` in the config): runs from before the last guard that changed model reliability do
  not count. An older run with 15 unsafe errors, from before a guard against recording a purchase order as an
  amendment, would otherwise have pushed the hard band to a dearer model for a bug that no longer exists.
- **Monotone:** a harder band never starts on a cheaper model than an easier band.

Today's table (`config/router.calibration.json`): DeepSeek in every band and for the main thread. Its evidence:
37 of 37 runs exact in band 0, 32 of 32 in band 1, 3 of 3 in band 2. When a new model or a harder case set changes
that evidence, the table changes with it; nothing else does.

## 5. What it logs, and where you see it

Every call adds one line to `runs/router/decisions.jsonl`: the model chosen and why (thread, supplier, difficulty,
band, refusals, each step up), the model the gateway actually served, tokens, the gateway's charge, seconds, and the
case and run folder it belongs to.

- **The audit pack** in the web app has a section *Which model did each step*: calls per model, and every step up the
  ladder with its reason.
- **`python -m harness.router.report <runs.jsonl>`** compares a router run with a fixed-model run case by case:
  exact, time, TrueForge's cost and the gateway's cost, the model mix and every step up.

## 6. Results

| | Cases | Exact | Unsafe | Calls on DeepSeek | Cost |
|---|---|---|---|---|---|
| Fixed DeepSeek V4.1 Flash (`msme-review`), the same 18 cases | 18 | 18 | 0 | all | $0.195 |
| TrueFoundry gateway router, our instructions | 2 | 2 | 0 | 0 of 24 | $0.61 |
| TrueFoundry gateway router, one-line wording | 3 | 3 | 0 | 36 of 64 | $0.85 |
| Our router (`msme-review-graph-routed`), 13 Dec | 18 | 18 | 0 | 334 of 334 | $0.193 |
| Fixed DeepSeek on the final code, one pass (a third of the 54 judged runs) | 18 | 18 | 0 | all | $0.213 |
| **Our router on the final code, 15 Dec** | **18** | **18** | **0** | **all** | **$0.247** |

On the final code the router cost about 16% more than fixed DeepSeek. Calibration keeps every call on DeepSeek, so on
these cases it buys headroom (a step up on refusals, 429s and 5xx), not savings.

The 18 cases are the full test set: three samples, J01–J12, hard-2, the base case and the 600-invoice hard case.

**What the first full run caught.** TrueForge passes a refused tool result to the model as the JSON string
`{"error": [{"type": "text", "text": "Rejected; …"}]}`, and the router counted only plain text starting "Rejected".
On hard-2 one fact was refused and the router did not step up; DeepSeek corrected it on its own and the case was
exact. We fixed the check, added a test with the exact string, and re-ran the full set (the table above).

## 7. Limits, stated plainly

- **No call stepped up in the 18-case run**, because calibration put every band on DeepSeek and no fact was refused.
  The escalation paths (refusal, context size, a 503 from the provider) are covered by `tests/test_router.py`
  against a fake gateway, not yet by a live run that needed them.
- The cost is the same as fixed DeepSeek because the router chose DeepSeek everywhere. Its value today is that this
  choice is measured and logged per call, and that it would change on evidence; the saving appears only when a band
  needs a stronger model.
- The flag weights are set by hand, and the calibration evidence comes from our synthetic cases.
- The router is an extra local service and is not in `docker-compose.yml` yet.

## 8. Run it

```bash
make router                                                    # the router on :8780 (its own terminal)
make configure                                                 # once: adds the "harness" provider to TrueForge
make register MODEL=harness/harness-router AGENT=msme-review-graph-routed
make calibrate                                                 # after new benchmark runs
```

Then pick `msme-review-graph-routed` in TrueForge, or run it headless with `harness.eval.runner --agent`. Details in
[RUN_IT_YOURSELF.md](RUN_IT_YOURSELF.md) section 7b.
