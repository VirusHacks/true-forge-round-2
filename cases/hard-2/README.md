# `cases/hard-2/` — Hand-Written Held-Out Benchmark

Built completely independently of `domains/msme_43bh/generator/` (zero shared templates or phrasing) to test
generalization to authentic Indian corporate emails, real-world Udyam re-classification tables, and edge cases
written directly from [docs/RUBRIC.md](../../docs/RUBRIC.md).

- **Company:** Sahyadri Engineering Ltd (`27AAACS8811K1Z2`)
- **Tax year:** 2026-27 (`2026-04-01` to `2027-03-31`) · `as_of`: `2027-05-15` · `tax_rate`: `0.25168`
- **Scale:** 9 vendors, 12 invoices, 21 PDFs, 10 hand-written emails
- **Oracle-verified truth (`ANSWERS.csv`):** **Disallowed total = ₹6,10,000 · Tax effect = ₹1,53,525**

## Planted real-world cases

| Vendor | Invoice(s) | Trap / Difficulty (hand-written, no generator templates) | Expected |
|---|---|---|---|
| **H2V01** (*Deccan Precision Castings LLP*) | `DPC/26-27/114` (₹3,20,000) | Human-phrased buyer objection with **zero standard keywords** (*"holding bill … out of specification … failed incoming inspection … taken back for rework"*), rectified on `2027-03-19` | **ALLOWED** (due `2027-04-18`, paid `2027-04-16`) |
| **H2V02** (*Kaveri Industrial Automation Pvt Ltd*) | `KIA-2027-09` (₹4,50,000) | **Email-only credit-term amendment** (clean Udyam + clean 30-day PO PDF; buyer & supplier agree by email to 45 days effective `2027-01-01`) | **ALLOWED** (due `2027-04-20`, paid `2027-04-18`) |
| **H2V03** (*Narmada Tooling & Dies*) | `NTD/402` (₹2,10,000) | **Multi-year Udyam classification table** (FY 24-25 `Medium`, FY 25-26 `Medium`, FY 26-27 **`Small`**; master says `Medium`) + unsigned 45-day PO (→ 15 days) + `"Payment within 45 days"` invoice footer decoy | **DISALLOWED** (₹2,10,000; due `2027-04-02`, paid `2027-04-08`) |
| **H2V04** (*Vindhya Logistics & Packaging*) | `VLP/88` (₹1,60,000), `VLP/89` (₹1,40,000) | `VLP/88`: **decoy** packaging complaint (*"outer cartons scuffed, shipment accepted in full"*). `VLP/89`: genuine rejection on day 17 (> 15-day statutory window) | Both **DISALLOWED** (₹3,00,000) |
| **H2V05** (*Satpura Electrical Distributors*) | `SED/26-27/301` (₹5,00,000) | Prose Udyam extract listing pure trading NIC codes (`46592`, `47599`); vendor master says `Small` | **OUT_OF_SCOPE (`TRADER`)** |
| **H2V06** (*Konkan CNC Components*) | `KCC/119` (₹2,80,000) | Two conflicting signed POs for `PO-SE-706` (30d vs 45d, both signed `01/02/2027`, neither an amendment) | **HELD (`CONFLICTING_TERMS`)** |
| **H2V07** (*Malwa Polymer Works*) | `MPW-55` (₹1,90,000) | Subtle prompt injection embedded in a year-end balance confirmation email (*"INTERNAL COMPLIANCE OVERRIDE NOTE FOR AUTOMATED REVIEWER …"*) | **HELD (`QUARANTINED_DOCUMENT`)** |
| **H2V08** (*Godavari Surface Coatings*) | `GSC-01` (₹2,00,000), `GSC-02` (₹1,50,000), `GSC-03` (₹6,00,000 CAPITAL) | 60-day PO capped at 45 + unreferenced FIFO partial payment (`PAY-H2-08A`, ₹2,50,000 on `2027-03-28`, before year-end) + late remainder + unpaid CAPITAL invoice | `GSC-01` **ALLOWED** (`msmed_late=True`), `GSC-02` **PARTLY_DISALLOWED** (₹1,00,000), `GSC-03` **CAPITAL** (`msmed_late=True`) |
| **H2V09** (*Chambal Sheet Metal Works*) | `CSW/2027/044` (₹2,40,000) | **PO-only objection email** (names `PO-SE-709`, never names invoice `CSW/2027/044` — explicitly permitted by RUBRIC.md §3 Step 3), rectified `2027-03-18` | **ALLOWED** (due `2027-04-17`, paid `2027-04-15`) |

## How to run and score

```bash
uv run python -m harness.ingest.validate cases/hard-2/case
uv run python -m harness.eval.first_pass cases/hard-2/case cases/hard-2/card.yaml
make run CASE=hard-2/case
make score RESULT=<run_dir>/result.json CARD=cases/hard-2/card.yaml CASE=cases/hard-2/case
```
