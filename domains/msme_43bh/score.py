"""Score an agent's result.json for an MSME case against the independent oracle.

  python -m domains.msme_43bh.score RESULT_JSON CARD_YAML [CASE_DIR]
"""

import json
import sys
from pathlib import Path

from harness.eval.score import Score, score

from .oracle import expected_answers

FIELDS = ["status", "reason", "disallowed_amount"]


def score_result(result: dict, card_path: str | Path, case_dir: str | Path | None = None) -> Score:
    ans = expected_answers(card_path)
    expected = {no: {"status": r["status"], "reason": r["reason"], "disallowed_amount": r["disallowed"]}
                for no, r in ans["invoices"].items()}
    got = {r["invoice_no"]: r for r in result.get("invoices", [])}
    totals = {"disallowed_total": ans["disallowed_total"], "tax_effect": ans["tax_effect"]}
    return score(expected, got, FIELDS, totals,
                 {k: result.get(k) for k in totals}, case_dir)


def main() -> None:
    result = json.loads(Path(sys.argv[1]).read_text())
    s = score_result(result, sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    print(s.summary())
    sys.exit(0 if s.passed else 1)


if __name__ == "__main__":
    main()
