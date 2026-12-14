"""The rules engine against the hand-worked golden cases in RUBRIC.md section 7."""

from datetime import date
from pathlib import Path

import pytest

from domains.msme_43bh.card import load_card
from domains.msme_43bh.rules import review

SAMPLES = Path(__file__).resolve().parents[1] / "cases" / "samples"


@pytest.mark.parametrize("case_id", ["G1", "G2", "G3"])
def test_golden_case(case_id):
    case, expected = load_card(SAMPLES / case_id / "card.yaml")
    result = review(case)
    got = result.by_invoice()
    assert result.disallowed_total == expected["disallowed_total"]
    assert result.tax_effect == expected["tax_effect"]
    assert {k: got[k].status for k in expected["status"]} == expected["status"]
    for inv, reason in expected.get("reasons", {}).items():
        assert got[inv].reason == reason
    for inv, late in expected.get("msmed_late", {}).items():
        assert got[inv].msmed_late is late


def test_g2_needs_both_objection_and_amendment():
    """D1 is allowed only when both pieces of evidence are found (the demo moment)."""
    case, _ = load_card(SAMPLES / "G2" / "card.yaml")
    d1 = review(case).by_invoice()["D1"]
    assert (d1.acceptance_date, d1.credit_days, d1.due_date) == (
        date(2027, 3, 15), 45, date(2027, 4, 29))


def test_stale_master_does_not_decide_scope():
    case, _ = load_card(SAMPLES / "G2" / "card.yaml")
    e1 = review(case).by_invoice()["E1"]          # master says Medium; certificate says Small
    assert e1.status == "DISALLOWED" and e1.credit_days == 15   # footer "Net 30" ignored


def test_unreferenced_payments_follow_order_of_time():
    case, _ = load_card(SAMPLES / "G3" / "card.yaml")
    got = review(case).by_invoice()
    assert got["K1"].due_date == date(2027, 3, 6) and got["K1"].status == "ALLOWED"
    assert got["K2"].due_date == date(2027, 4, 1) and got["K2"].status == "DISALLOWED"


def test_result_serialises():
    case, _ = load_card(SAMPLES / "G1" / "card.yaml")
    d = review(case).to_dict()
    assert d["tax_effect"] == 45302 and d["invoices"][0]["due_date"] == "2027-02-04"
