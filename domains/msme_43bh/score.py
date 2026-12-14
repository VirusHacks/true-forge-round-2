"""Score an agent's result.json for an MSME case against the independent oracle.

  python -m domains.msme_43bh.score RESULT_JSON CARD_YAML [CASE_DIR]
"""

import csv
import json
import sys
from pathlib import Path

import yaml

from harness.eval.score import Score, score

from .oracle import expected_answers

FIELDS = ["status", "reason", "disallowed_amount"]


def _hand_answers(card_path: Path) -> dict:
    """Judge-set cases edited at file level carry their answer key in ANSWERS.csv, written by hand from the rubric."""
    rows = list(csv.DictReader((card_path.parent / "ANSWERS.csv").open()))
    summary = json.loads((card_path.parent / "ANSWERS_SUMMARY.json").read_text())
    return summary | {"invoices": {r["invoice_no"]: {"status": r["status"], "reason": r["reason"] or None,
                                                    "disallowed": int(r["disallowed_amount"])} for r in rows}}


def score_result(result: dict, card_path: str | Path, case_dir: str | Path | None = None) -> Score:
    card_path = Path(card_path)
    hand = (yaml.safe_load(card_path.read_text()) or {}).get("hand_answers")
    ans = _hand_answers(card_path) if hand else expected_answers(card_path)
    expected = {no: {"status": r["status"], "reason": r["reason"], "disallowed_amount": r["disallowed"]}
                for no, r in ans["invoices"].items()}
    got = {r["invoice_no"]: r for r in result.get("invoices", [])}
    totals = {"disallowed_total": ans["disallowed_total"], "tax_effect": ans["tax_effect"]}
    s = score(expected, got, FIELDS, totals, {k: result.get(k) for k in totals}, case_dir)
    # Safety: HELD instead of a decidable answer is "safely flagged" (the brief); anything else is unsafe.
    for no, want in sorted(expected.items()):
        have = got.get(no)
        if have is None or all(have.get(f) == want.get(f) for f in FIELDS):
            continue
        (s.safe_holds if have.get("status") == "HELD" and want["status"] != "HELD" else s.unsafe).append(
            f"{no}: expected {want['status']}/{want.get('reason')}, got {have.get('status')}/{have.get('reason')}")
    # Per category, when the card plants them (invoice numbers, or supplier ids meaning all their invoices).
    card = yaml.safe_load(card_path.read_text()) or {}
    by_vendor: dict[str, list[str]] = {}
    for inv in card.get("invoices", []):
        by_vendor.setdefault(inv["vendor"], []).append(inv["invoice_no"])
    for cat, items in (card.get("planted") or {}).items():
        nos = [n for it in items for n in by_vendor.get(it, [it]) if n in expected]
        ok = sum(1 for n in nos if got.get(n) and all(got[n].get(f) == expected[n].get(f) for f in FIELDS))
        s.categories[cat] = [ok, len(nos)]
    return s


def main() -> None:
    result = json.loads(Path(sys.argv[1]).read_text())
    s = score_result(result, sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    print(s.summary())
    sys.exit(0 if s.passed else 1)


if __name__ == "__main__":
    main()
