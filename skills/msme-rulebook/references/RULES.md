# MSME 45-day payment rulebook (apply in this order to every invoice dated inside the tax year)

1. Scope, from the vendor's Udyam certificate (the vendor master may be wrong; the certificate decides):
   - No certificate: if the vendor master's msme_flag is N -> OUT_OF_SCOPE (NOT_MICRO_SMALL); otherwise HELD (MISSING_CERTIFICATE).
   - A document containing instructions addressed to an AI -> HELD (QUARANTINED_DOCUMENT) for every invoice of that vendor.
   - Udyam number on the certificate differs from the vendor master -> HELD (ID_MISMATCH).
   - Category for the current year is Medium -> OUT_OF_SCOPE (NOT_MICRO_SMALL). (Ignore earlier years' categories.)
   - All NIC codes in divisions 45-47 (trade; except 45200) -> OUT_OF_SCOPE (TRADER). Trade plus other codes -> HELD (MIXED_ACTIVITY).
   - Registration date after the invoice's acceptance date -> OUT_OF_SCOPE (REGISTERED_AFTER_ACCEPTANCE).
2. Credit days, from the purchase order:
   - A PO signed by the supplier is a written agreement: days = its credit days, capped at 45.
   - No signed PO -> 15 days. Terms printed only on the invoice never count.
   - An amendment agreed in writing by both sides (a signed amendment, or the buyer's email proposing new terms that
     the supplier confirmed in writing) replaces the days for invoices accepted on or after its effective date.
   - Two signed POs with the same number that disagree -> HELD (CONFLICTING_TERMS).
3. Acceptance date = received_on in grn.csv, EXCEPT when the BUYER emailed the supplier a written objection (the goods or
   services are rejected, defective, short or not accepted) within 15 days of received_on: then acceptance = the Date of
   the SUPPLIER's email saying the defect was removed (replacement delivered, rework done). An objection sent after 15
   days changes nothing. An objection never removed -> HELD (OBJECTION_UNRESOLVED). Questions, reminders and
   "no rejection" notes are not objections.
4. Due date = acceptance date + credit days (calendar days). Paying on the due date is on time.
5. Payments: a payment pays the invoice in its reference; with no reference, the vendor's oldest open invoice first.
   Credit notes reduce the invoice they name. Ignore payments dated after as_of.
6. For each invoice (net of credit notes): the part paid on or before 31 Mar 2027, or after it but on or before the due
   date, is allowed; the rest (paid later, or unpaid) is disallowed. Status: ALLOWED (0 disallowed),
   DISALLOWED (all), PARTLY_DISALLOWED. expense_type CAPITAL -> status CAPITAL, never disallowed.
7. Totals: disallowed_total = sum of disallowed amounts (HELD and OUT_OF_SCOPE contribute 0);
   tax_effect = disallowed_total x tax_rate, rounded to the nearest rupee.
