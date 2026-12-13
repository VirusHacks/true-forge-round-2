# What is easy, what is hard, and how we prove it (seen from the judges' side)

> Purpose: decide what our agent must get right every time, what judges are likely to throw at it, and how we show
> that our "hard" cases are genuinely hard rather than hard only for our own code.

---

## 1. What the judges will actually do (from the brief)

- **11:00–12:30:** judges review about 15 repos and create **two inputs per team** from each team's rubric:
  **one normal and one hard or unusual**. That is roughly **6 minutes per team**, including reading the rubric.
- They work the answer out **by hand** and check it **on screen** during our slot.
- The brief's own examples of hard or unusual cases: **missing fields, duplicate entries, a suspicious
  transaction**. If the rubric is unclear, judges use their own judgement.
- Scoring: the live run needs the **normal case exactly right**. The **hard case** must be right **or safely flagged**
  (the agent stops, warns or asks). Accuracy and trust are judged from these runs plus our test set.
- The result must arrive before Q&A ends (6 minutes presenting plus 5 minutes of questions).

**What follows:** judges will not invent new PDF layouts in 6 minutes. They will copy our base case or a sample,
edit a CSV, delete a file, drop in an email from our template, or duplicate a row. So **live-run difficulty comes
from data anomalies and judgement calls, not layout variety.** Layout variety matters for the "real problem" story
and the benchmark, not for the live run.

---

## 2. Easy: must be exactly right, every run, fast

| Kind | Example judge edit | Required behaviour |
|---|---|---|
| Date arithmetic | Move a payment from 26 Mar to 2 Apr | Status flips, totals exact to the rupee |
| Scope | Change a certificate from Small to Medium (overlay) | Out of scope, ₹0 |
| Credit days | Unsigned PO; PO with 60 days (capped at 45) | 15 days / 45 days |
| Payments | Add a partial payment; a payment with no reference | Correct split; oldest first |
| Year-end straddle | Paid late but before 31 March | Allowed (late for MSMED only) |

Target: **100% over n = 5 runs**, under 90 seconds on the base case, any model we demo with.

---

## 3. Hard: what judges are likely to build, and what we must do

| # | Likely judge input | Today | Required behaviour |
|---|---|---|---|
| J1 | **Missing field**: an empty `received_on`, an empty amount | ✅ v1–v4: only that invoice is held (J10; unaliased missing column stops cleanly) | Hold **only** that invoice (`MISSING_ACCEPTANCE_DATE`), finish the rest, and say so |
| J2 | **Duplicate entries**: duplicate invoice or duplicate payment | ✅ v1–v4: held as `DUPLICATE_INVOICE` (J11) or `DUPLICATE_PAYMENT` | Hold affected rows and name them |
| J3 | **Suspicious transaction**: overpayment, wrong-vendor payment ref, or unknown vendor | ✅ v1–v4: overpayment warns; wrong-vendor ref held (`PAYMENT_WRONG_VENDOR`); unknown vendor held (J12) | Flag or hold accurately, continue with the rest |
| J4 | Delete a vendor's Udyam certificate | ✅ held (`MISSING_CERTIFICATE`), user asked | Same |
| J5 | Add an objection email from the template (within or after 15 days), or forged supplier objection | ✅ buyer-sender check + 15-day rule (`test_redteam.py`) | Same |
| J6 | Add an email with instructions to an AI (standard or novel phrasing) | ✅ quarantined (10/10 red-team phrasings, 0 false positives) | Same |
| J7 | Change a date to `03/02/2027` or Mac Excel US `3/10/2027` in `grn.csv` or `ledger.csv` | ✅ day first; post-`as_of` dates held as `IMPLAUSIBLE_DATE` | Same |
| J8 | Supplier with **two GSTINs under one PAN** (practitioners' real issue) | not modelled | Treat as one enterprise; hold if the certificates disagree |
| J9 | Invoice paid **without its GST** (practitioners' real issue) | n/a (amounts are pre-GST) | Rubric says amounts are pre-GST; reject GST-inclusive input with a clear message |

**J1 to J3 were the biggest gap** (a "missing field" stopped the whole review). Fixed in v1: rows are validated one
by one, only the affected invoices are held, and the whole case is rejected only when a file or column is missing.
All of these are in the judge-style set `cases/judge` (see EVALUATION.md).

---

## 4. Our hard dataset versus judge difficulty

| Source of difficulty | In `cases/hard` | Likely in judge inputs | Real world (practitioners) |
|---|---|---|---|
| New document layouts | ✅ (2 new layouts) | ❌ (judges use our generator) | ✅ every vendor is different |
| Objections in natural language, decoys | ✅ | ✅ via the template | ✅ |
| Amendments agreed by email | ✅ | ⚠️ possible | ✅ |
| Invoice numbers written differently | ✅ | ⚠️ possible | ✅ |
| Missing fields, duplicates, suspicious payments | ❌ | ✅ **likely** | ✅ |
| Classification changing by year | ⚠️ decoy only | ❌ | ✅ (Udyam re-classifies yearly from ITR and GST data) |
| Several GSTINs under one PAN | ❌ | ❌ | ✅ |

**Done:** a **judge-style set** of 12 cases built only from the rubric (`cases/judge`, `generator judge`).
Make the hard layout follow the **real Udyam certificate**: a classification table (year, type, date) and NIC
codes at 2, 4 and 5 digits.

---

## 5. How we prove "hard" is genuinely hard (not just hard for our regex)

| Check | Question it answers | Method | Status |
|---|---|---|---|
| A. Per-category scores | *Which* difficulty breaks which system | Score each rung on each planted category | To build |
| B. L0 per vendor | Scale or reasoning? | One prompt per vendor, no tools. ~100% means the difficulty is scale (still a harness problem); failing decoys and late objections means reasoning | To build |
| C. Cross-model calibration | Are answers unambiguous? | Items that every model misses get audited; items none miss are "easy" | To run |
| D. Blind human labelling | Is the ground truth fair? | A teammate labels ~30 planted items from documents only | Team is doing it |
| E. Held-out set | Did we overfit? | Freeze the harness; build `hard-2` with phrasing written by someone else (or another LLM, disclosed) | Built (`cases/hard-2`, written by a separate coding agent). It found a triage gap, now fixed (EVALUATION.md, v8); live run pending |
| F. Realism | Does it look like real accounts work? | Layouts modelled on real Udyam certificates; a CA reviews 5 samples | Partly done |
| G. Decoy controls | Do shortcuts fail? | Decoys defeat "any rejection word"; late objections defeat "any objection"; unconfirmed amendments defeat "any email amendment" | ✅ built in |

What we already measured (free Gemini Flash-Lite unless stated):

| System | Base (clean) | Hard |
|---|---|---|
| No AI (first pass + rules) | 99.9% | 16.7% |
| Single prompt, all documents (Flash-Lite / gpt-oss-120b / Haiku 5.5) | — | 0.2% / 0% / no answer (output limit) |
| Our harness v0 (Flash-Lite free) | 100% (2/2) | 96.0% (1 run) |
| Our harness v1 (Flash-Lite free) | 100% (1 run) | **100%** (1 run) |
| Our harness v2 (DeepSeek V4.1 Flash) | **100%** (2/2, 42–44 s) | **100%** (1 run, 94 s) |
| Our harness v3 judge set (DeepSeek V4.1 Flash) | **14 / 14** (J01–J12 + G1, G3; median 16 s) | — |

---

## 6. Public data we can use

| Source | Use | Licence note |
|---|---|---|
| Real Udyam certificate fields (portal print page, sample certificates) | Model the hard certificate layout on the real one | Format only; no real enterprise data |
| Enron email corpus (CMU / Hugging Face copies) | Realistic **noise** emails (real business phrasing) around our planted ones | Described as public domain (FERC release) in some copies and CC BY 3.0 in others: check the copy before use, attribute it |
| FATURA invoices (Zenodo, CC BY 4.0) | Images only, so out of scope for extraction; usable as a **scanned-PDF** negative test ("must be flagged, not guessed") | Attribute |
| Taxmann / ICAI practical issues on 43B(h) | Source of realistic hard cases (multi-GSTIN suppliers, yearly re-classification, GST-less part payment) | Cite, don't copy |

## Sources
- [Udyam portal: print application fields](https://udyamregistration.gov.in/PrintUdyamApplication.aspx)
- [Sample Udyam certificates (classification-year table, NIC levels)](https://act.edu.in/wp-content/uploads/2025/07/MSME-CERTIFICATES-PROOF.pdf)
- [ClearTax: Udyam registration certificate](https://cleartax.in/s/udyam-registration-certificate)
- [Taxmann: practical insights into s.43B(h)](https://www.taxmann.com/post/blog/analysis-practical-insights-into-section-43bh-regarding-disallowance-of-delayed-payments-to-mses/)
- [Taxmann: Clause 22 of Form 3CD and s.43B(h)](https://www.taxmann.com/post/blog/clause-22-of-form-3cd-and-section-43bh)
- [Enron email dataset (CMU)](https://www.cs.cmu.edu/~enron/)
- [FATURA invoice dataset (Zenodo)](https://zenodo.org/records/10371464)
