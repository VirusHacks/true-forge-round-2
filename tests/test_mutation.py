"""Mutation tests: plant 10 realistic rule bugs in the engine and prove the independent oracle catches every one."""

from dataclasses import replace
from datetime import date as d
from pathlib import Path

import pytest
import yaml

from domains.msme_43bh import rules
from domains.msme_43bh.card import load_card
from domains.msme_43bh.oracle import expected_answers
from harness.fintools import allocation

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "cases/samples"
BASE_CARD = ROOT / "cases/base/card.yaml"


def _agrees_with_oracle(card_path: Path) -> bool:
    case, _ = load_card(card_path)
    eng = rules.review(case)
    ora = expected_answers(card_path)
    if (eng.disallowed_total, eng.tax_effect) != (ora["disallowed_total"], ora["tax_effect"]):
        return False
    for r in eng.invoices:
        o = ora["invoices"][r.invoice_no]
        if (r.status, r.reason, r.disallowed_amount) != (o["status"], o["reason"], o["disallowed"]):
            return False
        if "due_date" in o and (r.due_date, r.msmed_late) != (o["due_date"], o["msmed_late"]):
            return False
    return True


def _synthetic_edge_card(tmp_path: Path) -> Path:
    """Small card exercising vehicle-repair NIC 45200, capital goods, credit notes, post-as_of payments, FIFO."""
    card = {
        "case_id": "MUT-EDGE",
        "tax_year_start": d(2026, 4, 1),
        "as_of": d(2027, 5, 15),
        "tax_rate": "0.25168",
        "mode": "year_end_review",
        "vendors": [{
            "id": "VM", "name": "Garage Repair Works", "gstin": "27AAAAM0001A1Z5",
            "master": {"msme_flag": "Y", "category": "Small", "udyam_number": "UDYAM-MH-26-0009001"},
            "certificate": {"udyam_number": "UDYAM-MH-26-0009001", "category": "Small",
                            "registered_on": d(2022, 1, 1), "nic_codes": ["45200"]},
            "pos": [{"po_no": "PM-1", "credit_days": 30, "signed": True}],
            "amendments": [],
        }],
        "invoices": [
            {"invoice_no": "M-CAP", "vendor": "VM", "date": d(2027, 3, 1), "amount": 500_000,
             "po_no": "PM-1", "received_on": d(2027, 3, 1), "expense_type": "CAPITAL"},
            {"invoice_no": "M-CN", "vendor": "VM", "date": d(2027, 3, 2), "amount": 200_000,
             "po_no": "PM-1", "received_on": d(2027, 3, 2), "expense_type": "REVENUE"},
            {"invoice_no": "M-LATE", "vendor": "VM", "date": d(2027, 3, 5), "amount": 100_000,
             "po_no": "PM-1", "received_on": d(2027, 3, 5), "expense_type": "REVENUE"},
        ],
        "credit_notes": [
            {"id": "CN-M1", "vendor": "VM", "date": d(2027, 3, 10), "amount": 50_000, "reference": "M-CN"},
        ],
        "payments": [
            {"id": "PAY-POST", "vendor": "VM", "date": d(2027, 6, 1), "amount": 100_000, "reference": "M-LATE"},
        ],
    }
    p = tmp_path / "mut_edge.yaml"
    p.write_text(yaml.safe_dump(card, sort_keys=False))
    return p


def test_mutation_01_drop_45_day_cap_caught(monkeypatch):
    monkeypatch.setattr(rules, "MAX_AGREED_DAYS", 999)
    assert not _agrees_with_oracle(SAMPLES / "G1/card.yaml")


def test_mutation_02_wrong_no_agreement_days_caught(monkeypatch):
    monkeypatch.setattr(rules, "NO_AGREEMENT_DAYS", 30)
    assert not _agrees_with_oracle(SAMPLES / "G2/card.yaml")


def test_mutation_03_wrong_objection_window_caught(monkeypatch):
    monkeypatch.setattr(rules, "OBJECTION_WINDOW_DAYS", 30)
    assert not _agrees_with_oracle(SAMPLES / "G2/card.yaml")


def test_mutation_04_include_medium_enterprise_caught(monkeypatch):
    monkeypatch.setattr(rules, "IN_SCOPE_CATEGORIES", {"Micro", "Small", "Medium"})
    assert not _agrees_with_oracle(SAMPLES / "G1/card.yaml")


def test_mutation_05_include_traders_caught(monkeypatch):
    monkeypatch.setattr(rules, "TRADE_DIVISIONS", set())
    assert not _agrees_with_oracle(SAMPLES / "G3/card.yaml")


def test_mutation_06_drop_vehicle_repair_exception_caught(monkeypatch, tmp_path):
    monkeypatch.setattr(rules, "NON_TRADE_EXCEPTIONS", set())
    assert not _agrees_with_oracle(_synthetic_edge_card(tmp_path))


def test_mutation_07_count_unsigned_po_as_agreement_caught(monkeypatch):
    orig = rules.credit_days

    def buggy_credit_days(vendor, invoice, accepted):
        patched = replace(vendor, pos=tuple(replace(p, signed=True) for p in vendor.pos))
        return orig(patched, invoice, accepted)

    monkeypatch.setattr(rules, "credit_days", buggy_credit_days)
    assert not _agrees_with_oracle(SAMPLES / "G2/card.yaml")


def test_mutation_08_disallow_capital_purchase_caught(monkeypatch, tmp_path):
    orig_review = rules.review

    def buggy_review(case):
        patched = replace(case, invoices=tuple(replace(i, expense_type="REVENUE") for i in case.invoices))
        return orig_review(patched)

    monkeypatch.setattr(rules, "review", buggy_review)
    assert not _agrees_with_oracle(_synthetic_edge_card(tmp_path))


def test_mutation_09_ignore_credit_notes_caught(monkeypatch, tmp_path):
    orig_review = rules.review

    def buggy_review(case):
        return orig_review(replace(case, credit_notes=()))

    monkeypatch.setattr(rules, "review", buggy_review)
    assert not _agrees_with_oracle(_synthetic_edge_card(tmp_path))


def test_mutation_10_reverse_fifo_allocation_caught(monkeypatch):
    orig_alloc = allocation.allocate

    def buggy_allocate(debts, payments):
        reversed_debts = [replace(debt, order=tuple(-x if isinstance(x, int) else x for x in debt.order))
                          for debt in reversed(debts)]
        # Invert debt order so newest invoice is paid before oldest.
        inv_order = [replace(debt, order=(-idx,)) for idx, debt in enumerate(sorted(debts, key=lambda x: x.order))]
        _ = reversed_debts
        return orig_alloc(inv_order, payments)

    monkeypatch.setattr(rules, "allocate", buggy_allocate)
    assert not _agrees_with_oracle(SAMPLES / "G3/card.yaml")


@pytest.mark.parametrize("card_path", [SAMPLES / "G1/card.yaml", SAMPLES / "G2/card.yaml",
                                       SAMPLES / "G3/card.yaml", BASE_CARD])
def test_unmutated_engine_agrees_with_oracle(card_path):
    assert _agrees_with_oracle(card_path)
