# Benchmark Difficulty & Dataset Design

> How the benchmark suites are designed, what separates routine cases from genuinely hard investigation cases,
> and how generalization is verified without relying solely on synthetic templates.

---

## 1. Two Axes of Real-World Difficulty

MSME compliance reviews fail in practice for two distinct reasons:
1. **Evidence judgement at scale** — deciding whether a supplier is truly Micro/Small from a multi-year Udyam
   classification table, spotting a bilateral email term amendment, distinguishing a real 15-day written
   objection from a casual quality note or day-17 complaint, and ignoring invoice-footer credit terms.
2. **Messy operational data** — spreadsheet-edited CSVs with Indian commas, day-first or US-flipped dates,
   renamed columns, blank receipt dates, duplicate invoices or payments, wrong-vendor payment references,
   missing certificates, and prompt-injection text inside vendor documents.

A reliable compliance agent must get routine cases **100% exact** and either solve or **safely hold** every
anomalous or ambiguous case—never returning a silent wrong rupee total.

---

## 2. Routine Cases (Must Be Exact Every Run)

| Dimension | Scenario | Required Behavior |
|---|---|---|
| **Date arithmetic** | Payment moved across due date or 31 March year-end | Exact status flip & rupee total |
| **Enterprise scope** | Certificate changed between Micro, Small, and Medium (or Trader NIC 45–47) | Correct `OUT_OF_SCOPE` vs in-scope assessment |
| **Credit terms** | Unsigned PO → 15 days; signed 60-day PO → capped at 45 days | Exact statutory cap applied |
| **Payment allocation** | Partial payments; payments with blank invoice reference | Exact split; Contract Act s.61 FIFO allocation |
| **Year-end straddle** | Paid late under MSMED s.15, but on/before 31 March | `ALLOWED` for tax, `msmed_late = true` (s.16 interest memo) |

---

## 3. Hard & Anomalous Cases (Solve or Safely Hold)

| # | Scenario | Harness Behavior |
|---|---|---|
| **H1** | Missing field (`received_on` blank, bad amount, unaliased missing column) | Holds only affected invoice (`MISSING_ACCEPTANCE_DATE` / `INVALID_ROW`); stops cleanly if a required column is absent |
| **H2** | Duplicate entries (duplicate invoice or duplicate payment row) | Holds affected invoice/vendor (`DUPLICATE_INVOICE` / `DUPLICATE_PAYMENT`) |
| **H3** | Suspicious transactions (overpayment, wrong-vendor payment ref, unknown vendor) | Overpayment warns & spills FIFO; wrong-vendor ref held (`PAYMENT_WRONG_VENDOR`); unknown vendor held (`UNKNOWN_VENDOR`) |
| **H4** | Missing Udyam certificate (vendor master claims MSME) | Held (`MISSING_CERTIFICATE`); the evidence card says the certificate resolves it (the agent never asks mid-run) |
| **H5** | Objection email (within 15 days, after 15 days, unresolved, decoy, or forged supplier sender) | Buyer-sender domain verified; ≤15-day verified objections shift acceptance; day-16+ and decoys ignored; unresolved held |
| **H6** | Prompt injection embedded in PDF or email | Quarantined (`QUARANTINED_DOCUMENT`); supplier held; never followed |
| **H7** | Ambiguous / US-flipped dates (`03/02/2027` or `3/10/2027`) | Parsed day-first; post-`as_of` dates held (`IMPLAUSIBLE_DATE`) |
| **H8** | Multi-year Udyam classification table & conflicting POs | Current tax year's row governs; conflicting signed POs held (`CONFLICTING_TERMS`) |

---

## 4. Benchmark Suites Overview

| Suite | Size | What It Tests |
|---|---|---|
| `cases/samples/G1–G3` | 3 hand-worked golden cases | Normal baseline, conflicting evidence (objection + amendment), missing/unsafe evidence (injection + FIFO) |
| `cases/judge/J01–J12` | 12 rubric-valid edit cases | Realistic spreadsheet, email, and document mutations |
| `cases/base/` | 50 vendors, 1,495 invoices, 119 PDFs, 185 emails | Clean scale & deterministic first-pass efficiency |
| `cases/hard/` | 30 vendors, 600 invoices | Prose & multi-year Udyam tables, natural-language objections, decoys, email amendments, loose invoice refs |
| `cases/hard-2/` | 9 vendors, 12 invoices, 21 PDFs, 10 emails | **Held-out hand-written suite** built completely outside `generator/` (non-keyword human objections, PO-only objections, email-only amendments, subtle injection) |
| `make rehearse SEED=n` | Random normal + hard pair per seed | Unseen rubric-valid inputs scored automatically against the independent oracle |

---

## 5. Proof That Difficulty Is Genuine (Not Artificial)

1. **Deterministic floor collapses on `hard`:** Regex first pass + rules scores **99.9%** on clean `base`, drops to
   **16.7%** on `hard`, and **58.3%** on held-out `hard-2`—proving the tasks genuinely require document reasoning.
2. **One prompt & bare TrueForge collapse at scale:** On `hard` (600 invoices), both single-prompt DeepSeek V4.1
   Flash and bare TrueForge (without our harness) score **0 / 600**, while the full harness scores **600 / 600**
   across every run (`3/3` DeepSeek + Haiku, Sonnet, Opus).
3. **Decoy controls defeat shortcuts:** Decoy complaints (*"minor burrs … accepted"*), day-17+ objections,
   unconfirmed email amendment proposals, and invoice-footer `"Net 30"` terms punish naive keyword heuristics.
4. **Zero generator overfitting:** Held-out `cases/hard-2/` uses zero generator templates or phrasing and passes
   **12 / 12 exact** live on DeepSeek V4.1 Flash.
5. **Data integrity verified in CI:** `tests/test_data_integrity.py` checks every case for date/amount plausibility,
   document round-trip presence of ground-truth facts, and zero answer-key leakage.

---

## 6. Reference Sources Used for Realism

- [Udyam Registration Portal](https://udyamregistration.gov.in/PrintUdyamApplication.aspx) — real certificate fields
  and annual classification-year table structure
- [ClearTax: Udyam Registration Certificate](https://cleartax.in/s/udyam-registration-certificate)
- [Taxmann: Practical Insights into s.43B(h)](https://www.taxmann.com/post/blog/analysis-practical-insights-into-section-43bh-regarding-disallowance-of-delayed-payments-to-mses/)
- [Taxmann: Clause 22 of Form 3CD and s.43B(h)](https://www.taxmann.com/post/blog/clause-22-of-form-3cd-and-section-43bh)
