# Backlog: what to improve later

Points to work on after the finale. Each says where it came from. Nothing here is built yet.

## From the CA conversation (14 Dec 2026)

The CA's notes, in short:
- the Udyam certificate decides whether a supplier is under the MSMED Act;
- we solve the buyer's problem;
- whether the agreement is written or verbal matters;
- the actual due date must be shown;
- the AI should understand when interest has been discussed;
- buyers may avoid MSME suppliers because of the 3× interest.

1. **Flag any talk of interest.** Find emails, POs and invoices that mention interest: a supplier waiving it, an
   invoice clause such as "24% p.a. on overdue bills", or a negotiated rate. Put them on "Emails to read".
   - s.16 interest applies notwithstanding any agreement, so the figures don't change; a person reviews the email.
   - Needs: a pattern in the first pass, plus the AI's reading at year end. Confirm the legal reading with the CA.
2. **Say plainly whether the agreement is written or verbal.** For every supplier, show "written" (which document: a
   signed PO, a signed amendment, terms confirmed by both sides in email) or "verbal or none, so 15 days", with the
   quote. Today this is implied by the days used, not stated.
3. **Name the rule behind every date.** Each due date already shows its reason. Add the section: "15 days, because no
   written agreement (MSMED s.15)"; "acceptance moved to 15 Mar, because of a written objection within 15 days (s.2(b),
   Explanation)"; "interest at 3× bank rate (s.16)". Show this on the client page, in alerts and in the audit pack.
4. **Show where Tally and the law disagree.** For example: "Tally: 60 days. Legal limit: 15 days (no written
   agreement). Tally's due date: 15 Apr. Legal due date: 16 Feb." The mismatch is what the client needs to fix in their
   books and payment runs.
5. **Show invoice date against acceptance date.** When they differ (late delivery, rejection and replacement), say so,
   because the clock runs from acceptance.
6. **Make the supplier check visible.** A per-supplier card: Udyam number, category for this year (and history),
   activity (manufacturing, services, trading), registration date, and the result: covered, not covered (Medium or
   trader), or on hold.
7. **Check the certificate itself.** Verify each Udyam number against the government registry, not only the PDF the
   supplier sent.
8. **Answer the buyer's worry about buying from MSMEs.** "Why buy from someone who costs 3× interest?" Interest and
   the lost deduction only follow late payment.
   - Build a **payment-priority list**: what to pay first, by deadline and by what a delay costs (interest plus the
     tax effect).
   - Lead with "keep buying from MSMEs, pay on time" in the product's wording.
9. **Close the CA's 18 questions** in `CA_REVIEW.md`. Turn each answer into a rule change or a written confirmation,
   especially:
   - payment after 31 March but within the due date (Q7);
   - cheque date or clearance date (Q10);
   - a supplier reclassified during the year (Q4);
   - the successor to Form 3CD clause 22 under the 2025 Act (Q13).

## Known gaps already listed elsewhere

See `CLIENTS.md` section 5 and `PRODUCT.md` section 5:
- logins and roles per client firm;
- a Tally sync agent that runs next to TallyPrime;
- the Tally field names checked against a live TallyPrime;
- reading scanned documents (OCR);
- real payment and filing integrations;
- a year-round sample in the repo, dated to a fixed day.
