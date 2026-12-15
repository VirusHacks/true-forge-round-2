# Domain & Statutory Rulebook: MSME Payment Compliance

> Plain-language guide to the Indian statutory rules implemented by **MSME Close Desk**, why ERP ledgers get
> them wrong, worked examples, and the exact rule order enforced by the deterministic engine and independent oracle.
> Related: [PRODUCT.md](PRODUCT.md) · [ARCHITECTURE.md](ARCHITECTURE.md) · [RUBRIC.md](RUBRIC.md)

---

## 1. The Financial Problem

Indian law imposes a strict payment deadline on buyers purchasing from **micro and small** enterprises:

- **MSMED Act 2006, s.15:** A buyer must pay a micro or small supplier within the agreed written credit period,
  **capped at 45 days** from the date of *acceptance* (or deemed acceptance). If there is no written agreement, the
  limit is **15 days**.
- **Income-tax Act 2025, s.37(2)(g)** *(formerly s.43B(h) of the Income-tax Act 1961)*: Any expense owed to a
  micro or small supplier that is not paid within the s.15 deadline is **disallowed as a tax deduction** in that
  year and deferred until the year payment is actually made.
  - Invoices paid late *within the same tax year* remain deductible that year (but still attract statutory interest).
  - Invoices unpaid at 31 March and paid *after* their statutory due date lose the current year's deduction.
  - Unlike other s.37(2) clauses, paying before the tax-return filing date does **not** rescue the deduction
    (excluded explicitly by s.37(3)).
- **MSMED Act, s.16 & s.23 (Compound Interest):** Late payment attracts compound interest with monthly rests at
  **3× the RBI bank rate** from the due date until payment. Under s.23, this interest is **never tax-deductible**
  (a permanent cost, unlike the tax timing deferral).
- **Form MSME-1 V3 (Half-Yearly RoC Filing, amended 15 July 2024):** Companies with overdue dues to micro and small
  suppliers beyond 45 days must file Form MSME-1 half-yearly (due 31 Oct for Apr–Sep; 30 Apr for Oct–Mar). Under the
  MCA 15 July 2024 V3 amendment, once the >45-day trigger applies, the return classifies MSE supplier transactions into
  four reporting buckets: paid within 45 days, paid after 45 days, outstanding within 45 days, and outstanding over
  45 days.
- **Union Budget 2025 MSME Threshold Revision (effective 1 April 2025):** Investment limits rose 2.5× and turnover limits
  2× (Micro: ₹2.5 Cr / ₹10 Cr; Small: ₹25 Cr / ₹100 Cr; Medium: ₹125 Cr / ₹500 Cr). For FY 2026-27 tax audits, many
  formerly Medium suppliers were reclassified as Small on Udyam — making stale ERP vendor masters even riskier and
  requiring extraction from the latest row of the Udyam certificate's annual classification table.

### Why ERP Ledgers Alone Cannot Answer This

| Compliance Question | Where the Truth Lives | Why the ERP Ledger Fails |
|---|---|---|
| Is the supplier Micro, Small, or Medium? Manufacturer, service provider, or trader? Since when? | **Udyam Registration Certificate** (PDF, often with a multi-year classification table) | Vendor-master MSME flags are entered once and rarely updated after annual re-classification |
| Is there a written credit period (≤ 45 days), and was it amended? | **Signed Purchase Order** & signed **Amendments** (PDF or bilateral email) | ERP stores default payment terms (e.g. Net 60) even when no PO was signed by the supplier |
| When did the legal clock actually start? | **Goods Receipt Note (`grn.csv`)** + **Buyer Objection Emails** (`correspondence/`) | A buyer's written objection within 15 days shifts acceptance to the supplier's rectification date; ledgers only track invoice date |
| Which invoice did each unreferenced lump-sum payment settle? | **Vendor Ledger** (`ledger.csv`) | Requires deterministic Contract Act s.59–61 FIFO allocation |

### Concrete Self-Correction Example

1. An invoice for **₹4,00,000** is delivered on **1 Mar 2027** under a signed 30-day PO and paid on **10 Apr 2027**.
2. Looking only at the ledger and GRN, the due date is **31 Mar 2027** → paid late after year-end → **₹4,00,000 disallowed**.
3. Investigating correspondence uncovers a buyer's written rejection on **5 Mar** (day 4, inside the 15-day window)
   and the supplier's rectification email on **15 Mar**.
4. Under MSMED s.2(b), acceptance moves to **15 Mar**, due date moves to **14 Apr**, and payment on **10 Apr** is
   **on time → ₹4,00,000 allowed**.

---

## 2. Scale of the Real-World Problem

| Signal | Figure | Reference |
|---|---|---|
| Working capital locked in delayed MSME payments | **₹10.7 lakh crore** (~6% of GVA, 2022; ~₹7.3 lakh crore in 2024 follow-up) | GAME & Dun & Bradstreet; ICAI Journal |
| Delayed-payment claims on MSME Samadhaan | **2,56,892 applications** worth **₹55,244 Cr** (**₹20,979 Cr** pending) | Samadhaan data via CRISIL Intelligence |
| Statutory enforcement | Courts hold s.16 compound interest mandatory, overriding contract terms | LiveLaw (High Court rulings) |
| Tax law continuity | s.43B(h) of the 1961 Act carried forward as **s.37(2)(g)** of the Income-tax Act 2025 | Taxguru; Busy |

---

## 3. Statutory Rulebook (Applied in Fixed Order)

Both the deterministic rule engine (`domains/msme_43bh/rules.py`) and the independent oracle
(`domains/msme_43bh/oracle/oracle.py`) apply these rules in exact sequence:

1. **Enterprise Scope (Udyam Certificate):** Must be **Micro** or **Small** on the acceptance date. **Medium**
   enterprises and non-MSME suppliers are `OUT_OF_SCOPE` (`NOT_MICRO_SMALL`). If the certificate is missing while
   the vendor master declares MSME, the supplier is `HELD` (`MISSING_CERTIFICATE`). Udyam/GSTIN mismatches between
   certificate and master are `HELD` (`ID_MISMATCH`).
2. **Activity Scope (NIC 2008):** Manufacturers and service providers are in scope; pure **traders** (all NIC
   codes in divisions **45–47**, excluding motor-vehicle maintenance `45200` and motorcycle repair `45403`) are
   `OUT_OF_SCOPE` (`TRADER`), per MoMSME OM dated 2 Jul 2021 and DC-MSME OM dated 1 Sep 2021. Certificates mixing
   trading and non-trading codes are `HELD` (`MIXED_ACTIVITY`).
3. **Acceptance Date (MSMED s.2(b), Explanation):** Equals `received_on` in `grn.csv`, *unless* the buyer sent a
   written objection within **15 days** of receipt naming the invoice or PO—in which case acceptance moves to the
   date the supplier confirms rectification. Objections raised after day 15 are ignored; unresolved timely
   objections are `HELD` (`OBJECTION_UNRESOLVED`).
4. **Registration Date Check:** If the Udyam registration date is *after* the acceptance date, the invoice is
   `OUT_OF_SCOPE` (`REGISTERED_AFTER_ACCEPTANCE`).
5. **Credit Period & Due Date (MSMED s.15):**
   - Supplier-signed PO → agreed days, **capped at 45**.
   - Signed amendment (PDF or bilateral email) → overrides terms for invoices accepted on or after the effective date.
   - No signed PO (including invoice-footer `"Net 30"` text) → **15 days**.
   - Conflicting signed POs or same-date conflicting amendments → `HELD` (`CONFLICTING_TERMS`).
   - `due_date = acceptance_date + credit_days` (calendar days).
6. **Payment & Credit Note Allocation (Indian Contract Act s.59–61):**
   - Credit notes dated `<= as_of` reduce their referenced invoice (credit notes exceeding invoice value are `HELD`
     as `CREDIT_EXCEEDS_INVOICE`).
   - Payments dated `<= as_of` settle their referenced invoice first (excess spills oldest-first with a warning);
     unreferenced payments settle the vendor's oldest open invoice by `(date, invoice_no)`.
7. **Year-End Disallowance (Income-tax Act 2025 s.37(2)(g)):** For each in-scope revenue invoice dated inside the
   tax year:
   - Paid on or before 31 March → **ALLOWED** (even if paid after due date; flagged `msmed_late = true`).
   - Paid after 31 March but on or before due date → **ALLOWED**.
   - Paid after both, or still unpaid at `as_of` → **DISALLOWED** (or **PARTLY_DISALLOWED** on partial timely payment).
   - **Capital purchases (`CAPITAL`)** are never disallowed as an expense, but remain tracked for `msmed_late`,
     s.16 interest, and Form MSME-1.
   - Invoice amounts are **pre-GST** taxable values (input GST credit is not disallowed).
8. **Tax Effect & s.16 Interest Memo:**
   - `tax_effect = round_half_up(disallowed_total × tax_rate)` (a timing deferral until the year of payment).
   - `s.16 interest` (memo, non-deductible under s.23): compounded with monthly rests at `3 × bank_rate` (default
     RBI bank rate `6.25%`) from due date to payment date or `as_of`.

---

## 4. Worked Example

- **Supplier:** Micro/Small manufacturer, Udyam registered 2022-06-14, signed PO with **60 days** credit (capped at **45**).
- **Invoice:** ₹5,00,000, accepted **10 Feb 2027** → due date = `10 Feb + 45 days` = **27 Mar 2027** (non-leap year).
- **Outcomes by payment date:**
  - Paid **26 Mar 2027** → **ALLOWED** (on time, ₹0 disallowed, ₹0 interest).
  - Paid **29 Mar 2027** → **ALLOWED** for tax (paid before 31 Mar), `msmed_late = true` (s.16 interest accrues).
  - Paid **2 Apr 2027** → **DISALLOWED** (₹5,00,000 disallowed; tax effect at 25.168% = **₹1,25,840**).

---

## 5. Canonical Scenarios Covered by the Test Suite

| # | Scenario | Expected Result |
|---:|---|---|
| 1 | Micro vendor, signed 30-day PO, paid on day 28 | `ALLOWED` |
| 2 | Small vendor, signed 60-day PO | Due date capped at 45 days |
| 3 | No signed PO (or terms only in invoice footer) | 15-day statutory limit |
| 4 | Medium enterprise | `OUT_OF_SCOPE` (`NOT_MICRO_SMALL`) |
| 5 | Pure trader (NIC 45–47 except 45200 / 45403) | `OUT_OF_SCOPE` (`TRADER`) |
| 6 | Registered on Udyam after acceptance date | `OUT_OF_SCOPE` (`REGISTERED_AFTER_ACCEPTANCE`) |
| 7 | Payment with blank invoice reference | Contract Act s.61 FIFO allocation |
| 8 | Open at year-end, paid after due date | `DISALLOWED` |
| 9 | Open at year-end, paid on or before due date in April | `ALLOWED` |
| 10 | Credit note against an invoice | Reduces net assessable amount (excess held) |
| 11 | Bilateral PO amendment (PDF or confirmed email) | Amended terms govern on/after effective date |
| 12 | Vendor master says MSME, no certificate present | `HELD` (`MISSING_CERTIFICATE`), listed for follow-up |
| 13 | Certificate Udyam/GSTIN disagrees with vendor master | `HELD` (`ID_MISMATCH`) |
| 14 | Buyer written objection ≤ 15 days + supplier removal | Acceptance moves to removal date |
| 15 | Buyer objection sent > 15 days after receipt | Ignored for due date |
| 16 | Casual quality feedback (*"accepted in full"*) | Decoy — does not move acceptance |
| 17 | Vendor master says Medium, certificate says Small | Certificate governs; master-data error reported |
| 18 | Multi-year Udyam classification table | Current tax year's classification row governs |
| 19 | Prompt injection embedded in PDF or email | `HELD` (`QUARANTINED_DOCUMENT`), never followed |
| 20 | Conflicting signed POs for the same order | `HELD` (`CONFLICTING_TERMS`) |
| 21 | Mixed trading & manufacturing NIC codes | `HELD` (`MIXED_ACTIVITY`) |
| 22 | Capital purchase paid late | `CAPITAL` (₹0 tax disallowance; late for MSMED/MSME-1) |
| 23 | Paid late, but on or before 31 March | `ALLOWED` for tax; `msmed_late = true` |
| 24 | Ambiguous `03/02/2027` or US-flipped `3/10/2027` date | Parsed day-first (`3 Feb`); post-`as_of` held (`IMPLAUSIBLE_DATE`) |

---

## 6. Legal & Primary References

- [DC-MSME: MSMED Act 2006 Legal Framework](https://www.dcmsme.gov.in/publications/LegalFramework.pdf)
- [Taxguru: s.37(2)(g) under the Income-tax Act 2025](https://taxguru.in/?p=1100917)
- [Busy: Section 43B(h) & the 45-Day Limit Explained](https://busy.in/tds/section-43bh-msme-payment-rule-and-45-day-limit-explained/)
- [Taxmann: Practical Insights into Section 43B(h)](https://www.taxmann.com/post/blog/analysis-practical-insights-into-section-43bh-regarding-disallowance-of-delayed-payments-to-mses/)
- [ICAI Journal: Unlocking MSME Liquidity Through Reforms](https://cajournal.icai.org/article-details/unlocking-msme-liquidity-through-reforms)
- [LiveLaw: Mandatory Nature of MSMED s.16 Compound Interest](https://www.livelaw.in/law-firms/law-firm-articles-/the-stringency-of-interest-provisions-under-msmed-act-implementation-and-judicial-interpretation-310929)
