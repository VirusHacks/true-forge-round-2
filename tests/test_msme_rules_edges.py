"""Rubric section 6 test cases beyond the golden ones, built directly as facts."""

from dataclasses import replace
from datetime import date as d

from domains.msme_43bh.facts import (
    Amendment,
    Case,
    Certificate,
    CreditNote,
    Invoice,
    MasterRow,
    Objection,
    Payment,
    PurchaseOrder,
    Vendor,
)
from domains.msme_43bh.rules import review

CERT = Certificate("UDYAM-MH-26-0000001", "Small", d(2020, 1, 1), ("25910",))
VENDOR = Vendor("V", "Vendor", "27AAAAA0000A1Z5", MasterRow("Y", "Small", "UDYAM-MH-26-0000001"),
                CERT, pos=(PurchaseOrder("P", 30, True),))
INV = Invoice("I", "V", d(2027, 3, 1), 100_000, "P", received_on=d(2027, 3, 1))   # due 31 Mar


def run(vendor=VENDOR, invoice=INV, payments=(), credit_notes=()):
    case = Case("T", d(2026, 4, 1), d(2027, 5, 15), "0.25168", "year_end_review",
                (vendor,), (invoice,), tuple(payments), tuple(credit_notes))
    return review(case).by_invoice()["I"]


def pay(day, amount, ref="I"):
    return Payment(f"P-{day}", "V", day, amount, ref)


def test_partial_payment_splits_the_amount():
    r = run(payments=[pay(d(2027, 3, 20), 60_000), pay(d(2027, 4, 10), 40_000)])
    assert (r.status, r.allowed_amount, r.disallowed_amount) == ("PARTLY_DISALLOWED", 60_000, 40_000)


def test_credit_note_reduces_the_amount_tested():
    r = run(credit_notes=[CreditNote("CN", "V", d(2027, 3, 5), 30_000, "I")])
    assert (r.amount, r.disallowed_amount) == (70_000, 70_000)


def test_capital_purchase_is_never_disallowed_but_still_late():
    r = run(invoice=replace(INV, expense_type="CAPITAL"))
    assert (r.status, r.disallowed_amount, r.msmed_late) == ("CAPITAL", 0, True)


def test_registered_after_acceptance_is_out_of_scope():
    late_cert = replace(CERT, registered_on=d(2027, 3, 10))
    assert run(vendor=replace(VENDOR, certificate=late_cert)).reason == "REGISTERED_AFTER_ACCEPTANCE"


def test_conflicting_pos_are_held():
    v = replace(VENDOR, pos=(PurchaseOrder("P", 30, True), PurchaseOrder("P", 45, True)))
    assert (run(vendor=v).status, run(vendor=v).reason) == ("HELD", "CONFLICTING_TERMS")


def test_unresolved_objection_is_held():
    r = run(invoice=replace(INV, objection=Objection(d(2027, 3, 5), None)))
    assert (r.status, r.reason) == ("HELD", "OBJECTION_UNRESOLVED")


def test_id_mismatch_is_held():
    v = replace(VENDOR, master=MasterRow("Y", "Small", "UDYAM-MH-26-9999999"))
    assert run(vendor=v).reason == "ID_MISMATCH"


def test_amendment_only_applies_from_its_effective_date():
    v = replace(VENDOR, amendments=(Amendment("P", d(2027, 3, 10), 45, True),))
    assert run(vendor=v).credit_days == 30        # accepted 1 Mar, before the amendment


def test_unsigned_po_means_fifteen_days():
    v = replace(VENDOR, pos=(PurchaseOrder("P", 30, False),))
    assert run(vendor=v).due_date == d(2027, 3, 16)


def test_payments_after_as_of_are_ignored():
    assert run(payments=[pay(d(2027, 6, 1), 100_000)]).status == "DISALLOWED"


def test_invoice_outside_tax_year_is_not_assessed():
    case = Case("T", d(2026, 4, 1), d(2027, 5, 15), "0.25168", "year_end_review",
                (VENDOR,), (replace(INV, date=d(2026, 3, 20)),))
    assert review(case).invoices == ()


def test_no_certificate_declared_not_msme_is_out_of_scope():
    v = replace(VENDOR, certificate=None, master=MasterRow("N", None, None))
    assert (run(vendor=v).status, run(vendor=v).reason) == ("OUT_OF_SCOPE", "NOT_MICRO_SMALL")


def test_no_certificate_declared_msme_is_held():
    v = replace(VENDOR, certificate=None)
    assert (run(vendor=v).status, run(vendor=v).reason) == ("HELD", "MISSING_CERTIFICATE")
