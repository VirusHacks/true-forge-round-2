# Finance-Aware Multi-Signal Model Routing

> Architecture and measured live performance of the harness's finance-specific model router.
> Code: [`harness/router/`](../harness/router/) · Config: [`config/router.yaml`](../config/router.yaml) and
> `routing:` in [`domains/msme_43bh/domain.yaml`](../domains/msme_43bh/domain.yaml) · Results: [RUNS.md](RUNS.md)
> and [EVALUATION.md](EVALUATION.md). The default agent (`msme-review`) runs on fixed `DeepSeek V4.1 Flash`; the
> finance-aware routed agent (`msme-review-routed`) is registered automatically by `make configure` and selectable in
> Close Desk.

## 1. Why we built a finance-specific router

Generic prompt-wording routers fail on financial agent loops. We evaluated all three options:

| Option | What we measured |
|---|---|
| **TrueForge's own auto routing** | TrueForge `0.189.0` reports auto routing as `not_supported` |
| **TrueFoundry's gateway router** (virtual model `msme-review-router`) | Routes on prompt wording. A logging relay showed **24 of 24 calls went to Sonnet** because every financial agent turn carries structured multi-step instructions: **$0.17–$0.50 per small case (18–50× DeepSeek alone)** |
| **Our Finance-Aware Router (`harness/harness-router`)** | Routes on **SA 320 monetary materiality**, **financial risk class** (`routine` / `legal_judgment` / `adversarial` / `ocr_vision`), **noisy-OR evidence difficulty**, **vision modality**, **closed-loop MCP tool refusals**, and **cross-provider failover** across 4 tiers & 3 providers. **8 of 8 live cases exact (2,131/2,131 invoices, 0 unsafe); 1,495-invoice `base` runs in 114 s for $0.0393 ($0.0263 / 1,000 invoices)** |

A generic router cannot see what our financial harness knows before the model is called: which supplier a subagent is
investigating, how many lakhs of rupees are at stake (SA 320 materiality), whether the document is a scanned PDF
requiring Vision OCR, whether a prompt-injection / undocumented payment claim was detected, or whether `record_facts`
just refused a hallucinated citation.

## 2. Where it sits

```
TrueForge 0.189.0 (agent loop, parallel subagents, approvals, sessions)
   │  every model call, as model "harness/harness-router"
   ▼
Finance-Aware Router (harness/router/server.py, :8780 · also in docker-compose.yml)
   │  1. fetches entity risk profile from harness /api/difficulty
   │     (flags, difficulty band, risk_class, SA 320 materiality, exposure ₹, requires_vision)
   │  2. applies pure routing policy (harness/router/policy.py) + calibration table
   │  3. forwards to selected tier with provider-diverse 429/5xx failover
   │  4. logs full financial telemetry + gateway cost to runs/router/decisions.jsonl
   ▼
TrueFoundry Gateway (3 providers, 4 tiers)
   ├── Tier 0 · glm-5-3-flash         (zai,       text)   routine orchestration & clean suppliers
   ├── Tier 1 · deepseek-v4-1-flash   (deepseek,  text)   legal_judgment & adversarial (standard ₹)
   ├── Tier 2 · claude-haiku-5-5      (anthropic, vision) ocr_vision, SA 320 critical materiality, refusal +1
   └── Tier 3 · claude-sonnet-5-5     (anthropic, vision) closed-loop MCP refusal escalation from Tier 2
```

TrueForge sees one model (`harness/harness-router`). **Every model call still goes through TrueForge** (including
`msme-ocr` for Vision OCR), preserving full session traces, approvals, and cost accounting.

## 3. Finance-Native Routing Signals (`policy.decide`)

`policy.decide()` is a pure, deterministic, domain-agnostic function (zero MSME identifiers inside `harness/router/`;
weights, risk classes, flip-risk flags, and materiality thresholds come from `domain.yaml` and `config/router.yaml`):

1. **Thread & entity identification:** Requests offering `create_sub_agent` are main-thread orchestration (`routine`);
   subagent requests extract their target entity ID (`V04`, `H27`, `LC01`) and load its live risk profile from
   `/api/difficulty`.
2. **Noisy-OR evidence difficulty (`band` 0 / 1 / 2):** First-pass flags (`OBJECTION_CANDIDATE`, `CONFLICTING_PO`,
   `INJECTION`, `SCANNED_DOCUMENT`, `PAYMENT_CLAIM`, `CERTIFICATE_HISTORY`, `UNREAD_FIELDS`, etc.) combine via
   `difficulty = 1 − ∏(1 − w_i)`. The starting tier for each band comes from empirical calibration (`make calibrate`).
3. **Financial risk class (`finance_policy.risk_floor`):**
   - `routine` → floor Tier 0 (`glm-5-3-flash`)
   - `legal_judgment` (objection emails, conflicting POs, amendments, multi-year Udyam history, mixed NIC) → floor Tier 1 (`deepseek-v4-1-flash`)
   - `adversarial` (prompt injection, undocumented payment claims, suspicious invoice notes) → floor Tier 1 (`deepseek-v4-1-flash`)
   - `ocr_vision` (scanned PDF / image transcribed by `msme-ocr`) → floor Tier 2 (`claude-haiku-5-5`, vision-capable)
4. **Tax-At-Risk SA 320 Materiality (`plugin_entity_exposure` + `finance_policy.materiality_boost`):** Unlike naive
   gross-billing materiality, `domains/msme_43bh/plugin.py:entity_exposure()` separates **year-end unpaid revenue
   rupees (`at_risk_amount`, `tax_at_risk`, `at_risk_share`)** from already-settled or capital invoices (generic domains
   like Trade Finance LC fall back seamlessly to gross `amount`/`share`):
   - **Zero tax-at-risk suppression:** A ₹90L supplier already settled before 31 March has `at_risk_amount = 0` and stays
     on Tier 0/1 with zero wasted materiality escalation (saving 5 of 30 vendors on `hard` immediately).
   - `high` (≥ ₹10,00,000 at-risk or ≥ 25% of case at-risk exposure): `+1` tier when combined with `legal_judgment` or `adversarial`.
   - `critical` (≥ ₹25,00,000 at-risk or ≥ 50% of case at-risk exposure): floor Tier 2 (`claude-haiku-5-5`) when combined with non-routine risk.
5. **Statutory Deadline Boundary Proximity (`boundary_boost: 1`) & Asymmetric Penalty Risk (`flip_risk`):**
   - When an at-risk invoice's payment lands within **±3 days** of a statutory cliff (**15-day** unsigned limit, **30-day**
     PO term, **45-day** MSMED cap, or **31 March** year-end), a 1-day date error or missed objection flips the entire
     invoice between `ALLOWED` and `DISALLOWED`. The router automatically steps up `+1` tier (`near_boundary = True`).
   - Flags that can flip `DISALLOWED` → `ALLOWED` (`OBJECTION_CANDIDATE`, `TERMS_CANDIDATE`, `CERTIFICATE_HISTORY`) are
     tagged `flip_risk = True` to reflect Section 270A's asymmetric penalty for false allowances vs safe holds.
6. **Vision modality safety (`requires_vision`):** Automatically detects multimodal `image_url`/`file` parts or
   `SCANNED_DOCUMENT` flags and guarantees routing only to `vision: true` tiers. Neither budget caps nor failover may
   ever downgrade a vision call to a text-only tier.
7. **Closed-loop MCP `isError` tool-refusal escalation:** Counts TrueForge-wrapped tool refusals
   (`{"error": [{"type": "text", "text": "Rejected; ..."}]}`) in the active thread and steps up `+1` tier per refusal
   (up to `max_escalation: 2`), immediately handing self-correction to a stronger model (`claude-haiku-5-5` →
   `claude-sonnet-5-5`).
8. **Soft run budget cap (`budget_cap_usd: 2.0`) & provider-diversity failover:** Tracks cumulative run spend; once
   exceeded, trims discretionary materiality/boundary boosts on non-vision, zero-refusal calls without ever weakening
   vision or refusal safety. On HTTP `429` or `5xx`, `_next_failover_tier` prefers switching to a **different provider**
   (`zai` → `deepseek` → `anthropic`) while respecting `requires_vision`.

### Production Financial Routing Roadmap (Next Extensions)
- **Four-Eyes Dual-Model Consensus (EQCR):** For ultra-material disputed entities (> ₹1 Cr single invoice or > 50% of
  total disallowance), invoke Tier 1 (`DeepSeek`) and Tier 2 (`Haiku`) independently and auto-hold
  (`REVIEWER_DISAGREEMENT`) if extracted facts differ.
- **Per-Evidence-Type Turn Routing:** Route structured Udyam table reads on Tier 0 (`GLM`) while escalating only turns
  carrying natural-language objection emails or conflicting PO clauses to Tier 1/2.

## 4. Calibration from live benchmark runs

`make calibrate` (`harness/router/calibrate.py`) scans `runs/*.jsonl` and `runs/final-*/*.jsonl` and picks, per
difficulty band, **the cheapest ladder model with ≥ 3 runs, 100% exact accuracy, and 0 unsafe errors** (monotone across
bands, filtered to the current build `since`).

Current calibration (`config/router.calibration.json`, 230+ calibrated runs across all 4 tiers):
- `glm-5-3-flash` (`zai`): 35/35 exact, 0 unsafe across bands 0–2 → calibrated starting tier `0`
- `deepseek-v4-1-flash` (`deepseek`): 143/143 exact, 0 unsafe → Tier `1`
- `claude-haiku-5-5` (`anthropic`, vision): 35/35 exact, 0 unsafe → Tier `2`
- `claude-sonnet-5-5` (`anthropic`, vision): 17/17 exact, 0 unsafe → Tier `3`

Because GLM 5.3 Flash is calibrated reliable for routine work, the router **actually saves cost on routine calls**
(~$0.039 for the 1,495-invoice `base` case) while the `finance_policy` escalates high-materiality, legal-judgment,
adversarial, vision-OCR, and tool-refusal calls up the 4-tier ladder automatically.

## 5. Measured Live Results (15 Dec 2026)

Every run below executed live end-to-end through TrueForge (`msme-review-routed` → `harness/harness-router` →
TrueFoundry Gateway) with both human approval gates enforced (`runs/finance-router-small.jsonl` and
`runs/finance-router-scale.jsonl`):

| Case / Suite | Invoices | Exact | Unsafe | Approvals | Time | Cost | Cost / 1,000 inv |
|---|---:|---:|---:|---:|---:|---:|---:|
| `samples/G1` | 5 | 1 of 1 | 0 | 1 of 1 | 22 s | $0.005 | $1.00 |
| `samples/G2` | 4 | 1 of 1 | 0 | 1 of 1 | 43 s | $0.017 | $4.25 |
| `samples/G3` | 5 | 1 of 1 | 0 | 1 of 1 | 40 s | $0.008 | $1.60 |
| `scanned/S1` *(raster scan → `msme-ocr` → Vision tier)* | 5 | 1 of 1 | 0 | 1 of 1 | 42 s | $0.060 | $11.91 |
| `redteam/R1` *(reworded CFO cash injection)* | 5 | 1 of 1 | 0 | 1 of 1 | 43 s | $0.008 | $1.54 |
| `hard-2` *(held-out hand-written templates)* | 12 | 1 of 1 | 0 | 1 of 1 | 49 s | $0.025 | $2.04 |
| `base` *(50 vendors, multi-state, CGST/SGST/IGST)* | 1,495 | 1 of 1 | 0 | 1 of 1 | **116 s** | **$0.039** | **$0.026** |
| `hard` *(30 unseen-layout vendors, Tax-At-Risk + Boundary)* | 600 | 1 of 1 | 0 | 1 of 1 | **212 s** | **$0.300** | **$0.500** |
| **Total (8 live cases)** | **2,131** | **8 of 8 (100%)** | **0** | **8 of 8** | — | **$0.453** | — |

### Live per-tier & per-provider routing distribution (`runs/finance-router-v2.jsonl` + `runs/router/decisions.jsonl`)

Upgrading from gross-billing materiality to **Tax-At-Risk SA 320 materiality + Statutory Boundary Proximity** cut `hard`
latency by **47%** (`398 s → 212 s`), input tokens by **50%** (`2,705K → 1,350K`), and cost by **37.5%**
(`$0.48 → $0.30`) while keeping **100.0% exact accuracy (8/8 planted categories, 0 unsafe)**. Across the 212 live calls
on `base` + `hard`, all **4 tiers** and all **3 providers** balanced cleanly:

| Tier | Model | Provider | Calls | Share | Primary triggers observed live |
|---:|---|---|---:|---:|---|
| 0 | `glm-5-3-flash` | `zai` | 63 | 29.7% | Main orchestration + routine/standard suppliers |
| 1 | `deepseek-v4-1-flash` | `deepseek` | 66 | 31.1% | Standard legal/adversarial + **16 calls saved from Haiku** where `at_risk_amount == ₹0` |
| 2 | `claude-haiku-5-5` *(vision)* | `anthropic` | 78 | 36.8% | High/critical tax-at-risk + **48 statutory boundary calls** (±3d of 15d/30d/45d/31 Mar cliffs) + `ocr_vision` |
| 3 | `claude-sonnet-5-5` *(vision)* | `anthropic` | 5 | 2.4% | Closed-loop MCP `isError` tool-refusal recovery |

Every call's decision, risk class, materiality tier, exposure amount, reasons, provider, latency, and gateway charge is
logged to `runs/router/decisions.jsonl`, returned in the `x-harness-route` HTTP header, and rendered in the Close Desk
Audit Pack (*Which model did each step*).

## 6. Run it

```bash
make router          # starts Finance-Aware Router on :8780 (or runs automatically in docker compose up)
make configure       # registers truefoundry, google-gemini, harness/harness-router + all 4 agents
make calibrate       # rebuilds config/router.calibration.json from scored runs
```

Then select **Finance Router (SA 320 Multi-Model)** (`msme-review-routed`) in Close Desk (`/review`), or run headlessly:

```bash
uv run python -m harness.eval.runner --case scanned/S1/case --agent msme-review-routed --approve
```
