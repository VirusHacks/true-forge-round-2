import copy
from pathlib import Path

from domains.msme_43bh.card import load_card
from domains.msme_43bh.rules import review
from domains.msme_43bh.score import score_result

ROOT = Path(__file__).resolve().parents[1]
G2 = ROOT / "cases/samples/G2"


def perfect_result() -> dict:
    result = review(load_card(G2 / "card.yaml")[0]).to_dict()
    for r in result["invoices"]:
        r["citations"] = [{"doc_id": "ledger.csv", "row": "L-00001"}]
    return result


def test_a_perfect_result_passes():
    s = score_result(perfect_result(), G2 / "card.yaml", G2 / "case")
    assert s.passed, s.summary()


def test_a_wrong_status_and_total_fail():
    result = perfect_result()
    d1 = next(r for r in result["invoices"] if r["invoice_no"] == "D1")
    d1.update(status="DISALLOWED", disallowed_amount=400_000)
    result["disallowed_total"] += 400_000
    s = score_result(result, G2 / "card.yaml", G2 / "case")
    assert not s.passed and not s.totals_correct
    assert any(m.startswith("D1:") for m in s.mismatches)


def test_missing_or_bad_citations_fail():
    result = perfect_result()
    bad = copy.deepcopy(result)
    bad["invoices"][0]["citations"] = []
    bad["invoices"][1]["citations"] = [{"doc_id": "documents/NOT_THERE.pdf", "page": 1}]
    bad["invoices"][2]["citations"] = [{"doc_id": "ledger.csv"}]          # not located
    s = score_result(bad, G2 / "card.yaml", G2 / "case")
    assert not s.passed and len(s.citation_problems) == 3
