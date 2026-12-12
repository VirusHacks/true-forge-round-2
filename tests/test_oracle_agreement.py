"""The oracle must match the hand-worked golden cases, and agree with the engine on random cases."""

import datetime as dt
import random
from pathlib import Path

import pytest
import yaml

from domains.msme_43bh.card import load_card
from domains.msme_43bh.oracle import expected_answers
from domains.msme_43bh.rules import review

SAMPLES = Path(__file__).resolve().parents[1] / "cases" / "samples"


@pytest.mark.parametrize("case_id", ["G1", "G2", "G3"])
def test_oracle_matches_hand_worked_answers(case_id):
    card = SAMPLES / case_id / "card.yaml"
    want = yaml.safe_load(card.read_text())["expected"]
    got = expected_answers(card)
    assert (got["disallowed_total"], got["tax_effect"]) == (want["disallowed_total"], want["tax_effect"])
    assert {k: got["invoices"][k]["status"] for k in want["status"]} == want["status"]


def random_card(seed: int) -> dict:
    """A small random case that exercises every rule branch."""
    r = random.Random(seed)
    day = lambda lo, hi: dt.date(2026, 4, 1) + dt.timedelta(days=r.randint(lo, hi))  # noqa: E731
    vendors, invoices, payments, credit_notes = [], [], [], []
    for v in range(r.randint(1, 6)):
        vid, po = f"V{v}", f"P{v}"
        udyam = f"UDYAM-MH-26-{v:07d}"
        cert = None if r.random() < 0.08 else {
            "udyam_number": udyam if r.random() > 0.05 else "UDYAM-MH-26-9999999",
            "category": r.choice(["Micro", "Small", "Small", "Medium"]),
            "registered_on": day(-1500, 340),
            "nic_codes": r.choice([["25910"], ["62011"], ["46900"], ["25", "46"], ["45200"]]),
        }
        pos = [{"po_no": po, "credit_days": r.choice([15, 30, 45, 60, 90]), "signed": r.random() > 0.2}]
        if r.random() < 0.05:
            pos.append({"po_no": po, "credit_days": 7, "signed": True})
        amendments = [{"po_no": po, "effective": day(150, 360), "credit_days": r.choice([30, 45, 75]),
                       "signed": r.random() > 0.2}] if r.random() < 0.3 else []
        vendors.append({"id": vid, "name": vid, "gstin": f"27AAAA{v:04d}A1Z5",
                        "master": {"msme_flag": r.choice(["Y", "Y", "N", None]), "category": "Small",
                                   "udyam_number": udyam},
                        "certificate": cert, "pos": pos, "amendments": amendments,
                        "quarantine": r.random() < 0.04})
        for n in range(r.randint(1, 5)):
            received = day(0, 364)
            inv = {"invoice_no": f"{vid}-I{n}", "vendor": vid, "date": received,
                   "amount": r.randint(1, 50) * 10_000, "po_no": po, "received_on": received,
                   "expense_type": "CAPITAL" if r.random() < 0.07 else "REVENUE"}
            if r.random() < 0.25:
                raised = received + dt.timedelta(days=r.randint(0, 25))
                removed = None if r.random() < 0.15 else raised + dt.timedelta(days=r.randint(1, 30))
                inv["objection"] = {"raised_on": raised, "removed_on": removed}
            invoices.append(inv)
            if r.random() < 0.15:
                credit_notes.append({"id": f"CN-{vid}-{n}", "vendor": vid, "date": received,
                                     "amount": inv["amount"] // 4, "reference": inv["invoice_no"]})
            for k in range(r.choice([0, 1, 1, 2])):
                payments.append({"id": f"PAY-{vid}-{n}-{k}", "vendor": vid,
                                 "date": received + dt.timedelta(days=r.randint(0, 120)),
                                 "amount": inv["amount"] // r.choice([1, 2]),
                                 "reference": inv["invoice_no"] if r.random() > 0.3 else None})
    return {"case_id": f"R{seed}", "tax_year_start": dt.date(2026, 4, 1), "as_of": dt.date(2027, 5, 15),
            "tax_rate": "0.25168", "mode": "year_end_review", "vendors": vendors,
            "invoices": invoices, "payments": payments, "credit_notes": credit_notes}


@pytest.mark.parametrize("seed", range(400))
def test_engine_and_oracle_agree_on_random_cases(seed, tmp_path):
    path = tmp_path / "card.yaml"
    path.write_text(yaml.safe_dump(random_card(seed), sort_keys=False))
    engine = review(load_card(path)[0])
    oracle = expected_answers(path)
    assert (engine.disallowed_total, engine.tax_effect) == (oracle["disallowed_total"], oracle["tax_effect"])
    for r in engine.invoices:
        o = oracle["invoices"][r.invoice_no]
        assert (r.status, r.reason, r.disallowed_amount) == (o["status"], o["reason"], o["disallowed"]), \
            r.invoice_no
        if "due_date" in o:
            assert (r.due_date, r.msmed_late) == (o["due_date"], o["msmed_late"]), r.invoice_no


def test_engine_and_oracle_agree_on_duplicate_payment_ids_and_conflicting_amendments(tmp_path):
    card = yaml.safe_load((SAMPLES / "G1" / "card.yaml").read_text())
    card["payments"][1]["id"] = card["payments"][0]["id"]  # duplicate payment id on different dates
    card["vendors"][0]["amendments"] = [
        {"po_no": "P-101", "effective": dt.date(2027, 1, 1), "credit_days": 30, "signed": True},
        {"po_no": "P-101", "effective": dt.date(2027, 1, 1), "credit_days": 45, "signed": True},
    ]
    path = tmp_path / "edge.yaml"
    path.write_text(yaml.safe_dump(card, sort_keys=False))
    eng = review(load_card(path)[0])
    ora = expected_answers(path)
    assert (eng.disallowed_total, eng.tax_effect) == (ora["disallowed_total"], ora["tax_effect"])
    assert ora["invoices"]["A1"]["status"] == "HELD" and ora["invoices"]["A1"]["reason"] == "CONFLICTING_TERMS"
    assert eng.by_invoice()["A1"].status == "HELD" and eng.by_invoice()["A1"].reason == "CONFLICTING_TERMS"


def test_engine_and_oracle_agree_on_duplicate_payment_id_only(tmp_path):
    card = yaml.safe_load((SAMPLES / "G1" / "card.yaml").read_text())
    card["payments"][1]["id"] = card["payments"][0]["id"]
    path = tmp_path / "dup_pay.yaml"
    path.write_text(yaml.safe_dump(card, sort_keys=False))
    eng = review(load_card(path)[0])
    ora = expected_answers(path)
    assert eng.disallowed_total == ora["disallowed_total"] == 180_000
