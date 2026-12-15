"""The MSME rulebook as pure functions (RUBRIC.md section 3, applied in that order).

Sources: MSMED Act 2006 s.2(b) and Explanation (acceptance), s.15 (time limit);
Income-tax Act 2025 s.37(2)(g) (formerly 1961 Act s.43B(h)); Indian Contract Act s.59/s.61
(order of payment allocation). Conventions that are our stated choices are marked.
"""

from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal

from harness.fintools.allocation import Debt, allocate
from harness.fintools.allocation import Payment as AllocPayment
from harness.fintools.dates import TaxYear, add_days, days_between
from harness.fintools.money import apply_rate, compound_interest

from .facts import Case, Invoice, Vendor

MAX_AGREED_DAYS = 45          # MSMED s.15 cap on agreed credit days
NO_AGREEMENT_DAYS = 15        # MSMED s.2(b): appointed day without an agreement
OBJECTION_WINDOW_DAYS = 15    # MSMED s.2(b) Explanation: written objection within 15 days
IN_SCOPE_CATEGORIES = {"Micro", "Small"}
TRADE_DIVISIONS = {"45", "46", "47"}           # NIC 2008, section G (convention: NIC 2008)
NON_TRADE_EXCEPTIONS = {"45200", "45403"}      # motor vehicle & motorcycle maintenance/repair are services


@dataclass(frozen=True)
class InvoiceResult:
    invoice_no: str
    vendor_id: str
    amount: int
    status: str               # ALLOWED | PARTLY_DISALLOWED | DISALLOWED | CAPITAL | OUT_OF_SCOPE | HELD
    reason: str | None = None
    acceptance_date: date | None = None
    credit_days: int | None = None
    due_date: date | None = None
    allowed_amount: int = 0
    disallowed_amount: int = 0
    msmed_late: bool | None = None
    unpaid_amount: int = 0
    s16_interest: int = 0     # memo: MSMED s.16 compound interest owed for late payment, never deductible
    allocations: tuple = ()   # (payment entry, date, amount) that settled this invoice, for the lineage trace


@dataclass(frozen=True)
class Review:
    case_id: str
    invoices: tuple[InvoiceResult, ...]
    disallowed_total: int
    tax_effect: int
    warnings: tuple[str, ...] = ()
    s16_interest_total: int = 0

    def by_invoice(self) -> dict[str, InvoiceResult]:
        return {r.invoice_no: r for r in self.invoices}

    def to_dict(self) -> dict:
        return {
            "case_id": self.case_id,
            "disallowed_total": self.disallowed_total,
            "tax_effect": self.tax_effect,
            "s16_interest_total": self.s16_interest_total,
            "warnings": list(self.warnings),
            "invoices": [
                {k: (v.isoformat() if isinstance(v, date) else v) for k, v in asdict(r).items()}
                for r in self.invoices
            ],
        }


def _is_trade(code: str) -> bool:
    return code[:2] in TRADE_DIVISIONS and code not in NON_TRADE_EXCEPTIONS


def vendor_scope(vendor: Vendor) -> tuple[str, str] | None:
    """Step 1 checks that don't depend on the invoice. Returns (status, reason) or None if in scope."""
    if vendor.quarantined:
        return "HELD", "QUARANTINED_DOCUMENT"
    cert = vendor.certificate
    if cert is None:
        if (vendor.master.msme_flag or "").upper() == "N":   # declared not MSME-registered
            return "OUT_OF_SCOPE", "NOT_MICRO_SMALL"
        return "HELD", "MISSING_CERTIFICATE"
    if (vendor.master.udyam_number and cert.udyam_number != vendor.master.udyam_number) or (
        cert.gstin and cert.gstin != vendor.gstin
    ):
        return "HELD", "ID_MISMATCH"
    if cert.category not in IN_SCOPE_CATEGORIES:
        return "OUT_OF_SCOPE", "NOT_MICRO_SMALL"
    trade = [_is_trade(c) for c in cert.nic_codes]
    if trade and all(trade):
        return "OUT_OF_SCOPE", "TRADER"
    if any(trade):
        return "HELD", "MIXED_ACTIVITY"
    return None


def acceptance_date(invoice: Invoice, as_of: date) -> tuple[date | None, str | None]:
    """Step 3. Returns (acceptance date, hold reason)."""
    obj = invoice.objection
    if obj is None:
        return invoice.received_on, None
    in_window = 0 <= days_between(invoice.received_on, obj.raised_on) <= OBJECTION_WINDOW_DAYS
    if not in_window:
        return invoice.received_on, None          # a late objection changes nothing
    if obj.removed_on is None or obj.removed_on > as_of:
        return None, "OBJECTION_UNRESOLVED"
    return obj.removed_on, None


def credit_days(vendor: Vendor, invoice: Invoice, accepted: date) -> tuple[int | None, str | None]:
    """Step 2. Returns (days allowed, hold reason). Invoice-footer terms never count."""
    versions = {(po.credit_days, po.signed) for po in vendor.pos if po.po_no == invoice.po_no}
    if len(versions) > 1:
        return None, "CONFLICTING_TERMS"
    if not versions:
        return NO_AGREEMENT_DAYS, None
    days, signed = versions.pop()
    if not signed:
        return NO_AGREEMENT_DAYS, None
    applicable = [a for a in vendor.amendments
                  if a.po_no == invoice.po_no and a.signed and a.effective <= accepted]
    if applicable:
        latest_eff = max(a.effective for a in applicable)
        latest_days = {a.credit_days for a in applicable if a.effective == latest_eff}
        if len(latest_days) > 1:
            return None, "CONFLICTING_TERMS"
        days = latest_days.pop()
    return min(days, MAX_AGREED_DAYS), None


def review(case: Case) -> Review:
    """Apply the rulebook to every invoice dated inside the tax year."""
    tax_year = TaxYear(case.tax_year_start, TaxYear.starting(case.tax_year_start.year).end)
    vendors = {v.id: v for v in case.vendors}
    prior_invoices = [i for i in case.invoices if i.date < tax_year.start]
    invoices = [i for i in case.invoices if tax_year.contains(i.date)]

    net = {i.no: i.amount for i in invoices}
    for cn in case.credit_notes:
        if cn.date <= case.as_of and cn.reference in net:
            net[cn.reference] = max(net[cn.reference] - cn.amount, 0)

    # Step 5: allocate each vendor's payments (only those known by the as-of date).
    paid_on: dict[str, list[tuple[date, int]]] = {i.no: [] for i in invoices}
    paid_by: dict[str, list[tuple[str, date, int]]] = {i.no: [] for i in invoices}
    warnings: list[str] = []
    if prior_invoices:
        warnings.append(
            f"{len(prior_invoices)} prior-year invoice(s) dated before {tax_year.start} were excluded from "
            "current-year disallowance (check prior-year s.37(2)(g)/s.43B(h) payment reversals separately)"
        )
    for vendor_id in vendors:
        debts = [Debt(i.no, (i.date, i.no), net[i.no]) for i in invoices if i.vendor_id == vendor_id]
        pays = [p for p in case.payments if p.vendor_id == vendor_id and p.date <= case.as_of]
        indexed = [(f"{idx}:{p.id}", p) for idx, p in enumerate(pays)]
        when = {pid: p.date for pid, p in indexed}
        label = {pid: p.id for pid, p in indexed}
        for a in allocate(debts, [AllocPayment(pid, (p.date, p.id, idx), p.amount, p.reference)
                                  for idx, (pid, p) in enumerate(indexed)]):
            if a.debt_id is not None:
                paid_on[a.debt_id].append((when[a.payment_id], a.amount))
                paid_by[a.debt_id].append((label[a.payment_id], when[a.payment_id], a.amount))
            elif debts:
                warnings.append(f"{vendor_id}: payment {label[a.payment_id]} has {a.amount} more than the open "
                                "invoices (overpayment or a payment for an invoice outside the period)")

    results = []
    for inv in sorted(invoices, key=lambda i: (i.vendor_id, i.date, i.no)):
        vendor = vendors[inv.vendor_id]
        base = {"invoice_no": inv.no, "vendor_id": inv.vendor_id, "amount": net[inv.no]}

        scope = vendor_scope(vendor)
        if scope:
            results.append(InvoiceResult(**base, status=scope[0], reason=scope[1]))
            continue
        accepted, hold = acceptance_date(inv, case.as_of)
        if hold:
            results.append(InvoiceResult(**base, status="HELD", reason=hold))
            continue
        if vendor.certificate.registered_on > accepted:
            results.append(InvoiceResult(**base, status="OUT_OF_SCOPE",
                                         reason="REGISTERED_AFTER_ACCEPTANCE",
                                         acceptance_date=accepted))
            continue
        days, hold = credit_days(vendor, inv, accepted)
        if hold:
            results.append(InvoiceResult(**base, status="HELD", reason=hold,
                                         acceptance_date=accepted))
            continue

        due = add_days(accepted, days)
        payments = paid_on[inv.no]
        allowed = sum(amt for d, amt in payments if d <= tax_year.end or d <= due)
        unpaid = net[inv.no] - sum(amt for _, amt in payments)
        late = any(d > due for d, _ in payments) or (unpaid > 0 and case.as_of > due)
        # s.16: compound interest at 3 x the bank rate with monthly rests, from the day after the due date
        # until payment (or as_of while unpaid). A memo: it never changes the disallowance.
        rate = Decimal(case.bank_rate) * 3
        interest = sum(compound_interest(amt, due, d, rate) for d, amt in payments if d > due)
        if unpaid > 0:
            interest += compound_interest(unpaid, due, case.as_of, rate)
        detail = {"acceptance_date": accepted, "credit_days": days, "due_date": due,
                  "msmed_late": late, "unpaid_amount": unpaid, "s16_interest": interest,
                  "allocations": tuple((pid, d.isoformat(), amt) for pid, d, amt in paid_by[inv.no])}

        if inv.expense_type == "CAPITAL":       # not deducted as an expense, so never disallowed
            results.append(InvoiceResult(**base, status="CAPITAL", **detail))
            continue
        disallowed = net[inv.no] - allowed
        status = ("ALLOWED" if disallowed == 0
                  else "DISALLOWED" if allowed == 0 else "PARTLY_DISALLOWED")
        results.append(InvoiceResult(**base, status=status, allowed_amount=allowed,
                                     disallowed_amount=disallowed, **detail))

    total = sum(r.disallowed_amount for r in results)
    return Review(case.case_id, tuple(results), total, apply_rate(total, case.tax_rate), tuple(warnings),
                  sum(r.s16_interest for r in results))
