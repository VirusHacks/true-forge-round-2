# MSME payments and the tax deduction: our reading of the law, for a CA's opinion

*MSME Close Desk, team Husttlers. December 2026. All company and supplier data shown to you is made up.*

We have built a tool for companies and CA firms. A small worked case (four invoices, with the documents and our answer) comes with this note: `ca-sample/Acme_sample_case.zip`. We would value your view on two things: **whether we read the law
correctly**, and **whether the tool would help in practice**. The questions are in section 6. You can answer only the
ones you have a view on.

## 1. The problem, in one paragraph

A buyer must pay a **micro or small** supplier within **15 days** of accepting the goods or services, or within the
period agreed **in writing**, which can be at most **45 days** (MSMED Act, s.15). If it pays late:

- it owes the supplier **compound interest at three times the RBI bank rate** (s.16), and that interest is **not
  deductible** (s.23);
- since FY 2023-24, the expense is **not deductible in the year** if it is still unpaid past that limit at the year end.
  It becomes deductible in the year it is actually paid (Income-tax Act 1961 s.43B(h); s.37(2)(g) of the Income-tax Act
  2025);
- companies must report dues to such suppliers outstanding beyond 45 days in **Form MSME-1** every half year, and the
  tax auditor reports the disallowance in the **tax-audit report**.

The hard part is not the rule but the **facts**. The accounting system usually records the ERP's credit terms and the
invoice date. The real deadline depends on:

- the supplier's Udyam certificate;
- the signed purchase order;
- the date goods were actually accepted;
- emails in which the buyer rejected the goods.

These are spread across PDFs and inboxes.

## 2. What the tool does

1. **Collects the evidence** all year. The accounts team forwards invoices, purchase orders, Udyam certificates and
   supplier emails to an email address, or uploads them. The tool can also read the books from **TallyPrime**, read-only.
2. **Works out each invoice's legal due date** with fixed rules (section 3), and shows the reason for every date and
   every rupee, with a link to the document it came from.
3. **Warns before deadlines.** An email goes out a few days before an invoice falls due, and a weekly summary every
   Monday. It shows what is overdue, the interest building up, and what would not be deductible if still unpaid on
   31 March.
4. **Holds what it cannot decide.** If a document is missing or the evidence conflicts, it does **not guess**. It marks
   the invoice "on hold" and names the one document that would settle it.
5. **At year end**, an AI assistant reads the flagged evidence (for example, whether an email is really a rejection),
   and fixed rules compute every figure. A person must approve the payment list and the filing. The output is a
   **tax-audit schedule** with the source of every line, a **draft Form MSME-1**, and an **interest working**.

The AI never calculates money. It only reads documents and must quote them; every rupee comes from the rules below.

## 3. The rules we apply, in this order

**Step 1. Is the supplier covered?** We go by the **Udyam certificate**, not by the supplier master in the books.
- No certificate: on hold, unless the books say the supplier is not an MSME.
- Udyam number on the certificate differs from the books: on hold.
- Category for the current year is **Medium**: not covered. Only Micro and Small are.
- **Trader** (every activity code is in NIC divisions 45 to 47, except 45200, vehicle repair): not covered. Trading
  together with manufacturing or services: on hold.
- Registered **after** the goods were accepted: not covered for that invoice.

**Step 2. How many days?**
- A purchase order **signed by the supplier** is a written agreement: its credit days apply, capped at **45**.
- No signed agreement: **15 days**. Terms printed only on the supplier's invoice do **not** count.
- A later amendment agreed in writing by both sides changes the days for invoices accepted on or after its date.
- Two signed versions that disagree: on hold.

**Step 3. When were the goods accepted?**
- Normally, the date in the goods-receipt record.
- **Exception (s.2(b), Explanation):** if the buyer objected in writing within **15 days** of delivery (rejected,
  defective, short supply), acceptance is the date the supplier removed the defect. An objection after 15 days changes
  nothing. An objection never resolved: on hold.

**Step 4. Due date** = acceptance date + days, in calendar days. Paying **on** the due date is on time.

**Step 5. Which invoice did a payment pay?** The one it names. If it names none, the supplier's oldest unpaid invoice
first (Indian Contract Act s.59 to s.61). Credit notes reduce the invoice they name.

**Step 6. How much is not deductible this year?** For each invoice:
- **allowed**: the part paid on or before 31 March, or after 31 March but on or before its due date;
- **not deductible this year**: the rest, meaning paid after the due date in the next year, or still unpaid.

The amount used is the **value before GST** (GST on which input credit is claimed is not an expense). **Capital**
purchases are not treated as disallowed.

**Step 7. Tax effect** = amount not deductible × the company's tax rate (we use 25.168% for a company under s.115BAA).

**Interest (s.16):** compound interest with monthly rests at 3 × the RBI bank rate (6.25%, so 18.75% a year), from the
day after the due date until payment. Shown separately, never deducted.

## 4. Three worked examples

**A. An objection moves the date.** A ₹4,00,000 invoice is delivered on 1 Mar 2027, under a signed 30-day purchase
order, and paid on 10 Apr 2027.
- Without the objection: due 31 Mar 2027, paid late, so **₹4,00,000 is not deductible** for FY 2026-27.
- The buyer emailed a rejection on 5 Mar, and the supplier replaced the goods on 15 Mar. So acceptance is 15 Mar, the
  due date is 14 Apr, and payment on 10 Apr is **on time: fully deductible**.

**B. No written agreement.** The supplier's invoice says "Net 60 days", but no signed PO exists. We use **15 days**.
Goods accepted 1 Feb, so due 16 Feb. Paid 20 Mar: late, but paid within the same year, so **deductible this year**. The
company still owes s.16 interest for 32 days, and that interest is not deductible.

**C. Due date after the year end.** Accepted 20 Mar 2027 under a signed 45-day PO, so due 4 May 2027. Paid 1 May 2027.
We treat this as **deductible for FY 2026-27**, because it was paid within the legal limit.

## 5. What we report

- **Tax-audit schedule**: every invoice not deductible, with dates, amounts and the document behind each.
  Today this is Form 3CD clause 22; we expect the successor form under the 2025 Act.
- **Form MSME-1 (draft)**: amounts owed to micro and small suppliers that were unpaid at the half-year end more than
  45 days after acceptance. Half-years end 30 September and 31 March; filings are due 31 October and 30 April.
- **Interest working**: s.16 interest per invoice.
- **On-hold list**: each invoice we could not decide, and the document that would settle it.

## 6. Questions for you

Please mark each one *Agree*, *Disagree* or *Depends*, and add a line if you can.

| # | Our reading | Your view |
|---|---|---|
| 1 | The **Udyam certificate** decides whether a supplier is micro or small, not the supplier master in the books | |
| 2 | **Traders** (NIC 45 to 47 only) are not covered by s.15 and s.43B(h) / s.37(2)(g). Mixed trade and manufacturing should be checked by a person | |
| 3 | The supplier must be registered **on or before the date of acceptance** for that invoice to be covered | |
| 4 | Only the **current year's category** counts. A supplier reclassified from Small to Medium during the year: which date decides? | |
| 5 | Only a **written agreement signed by both sides** (a signed PO, or an amendment both agreed) sets the credit period. **Invoice-footer terms** don't count | |
| 6 | The 15 or 45 days run from **acceptance**, and a written objection within 15 days moves acceptance to the date the defect was removed | |
| 7 | A payment **after 31 March but within the due date** keeps the expense deductible for the earlier year (example C) | |
| 8 | The amount not deductible is the **value before GST** when input credit is claimed | |
| 9 | **Capital purchases** are outside this disallowance | |
| 10 | The **payment date** is the date in the books (cheque or transfer date). Should it be the clearance date? | |
| 11 | Unallocated payments settle the **oldest invoice first** | |
| 12 | s.16 interest: **monthly compounding at 3 × bank rate**, from the day after the due date | |
| 13 | Under the **Income-tax Act 2025**, which form and clause replace Form 3CD clause 22 for this? | |
| 14 | Anything we have **missed**: other exceptions, common disputes, case law you rely on | |

And about the tool itself:

| # | Question | Your view |
|---|---|---|
| 15 | Would a weekly email of "due this week / already late / documents missing" help your clients' accounts teams? | |
| 16 | Would the tax-audit schedule, with a link to the document behind each line, save you time in a tax audit? | |
| 17 | Would your clients forward documents to an email address? Or is reading from Tally more practical? | |
| 18 | What would you need to trust it: a sample audit file, a review of the rules, something else? | |

Thank you. Your answers will go straight into the rules. Each rule above is one line of code, so a correction takes
minutes.
