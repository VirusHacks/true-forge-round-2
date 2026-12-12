"""The judge simulator's random inputs must be answerable. Across many seeds, without a model, every invoice of a
supplier the first pass did not flag matches the answer key exactly, and every invoice that is wrong belongs to a
supplier sent to the model (the judgement the model makes live, e.g. an objection email)."""

from pathlib import Path

import pytest

from domains.msme_43bh.generator.judge_set import build_judge_set
from domains.msme_43bh.generator.rehearse import build_pair
from domains.msme_43bh.generator.render import render_case
from domains.msme_43bh.score import score_result
from tests.test_judge_set import _floor_in

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("seed", range(1, 21))
def test_random_judge_inputs_are_consistent(seed, tmp_path):
    cases = build_pair(ROOT / "cases/samples", seed)
    build_judge_set(ROOT / "cases/samples", tmp_path / "rehearse", lambda c, d, s: render_case(c, d, seed=s),
                    cases=cases)
    for jc in cases:
        start, result = _floor_in(tmp_path, f"rehearse/{jc.id}")
        flagged = set(start["flagged_for_investigation"])
        s = score_result(result, tmp_path / "rehearse" / jc.id / "card.yaml")
        vendor_of = {r["invoice_no"]: r["vendor_id"] for r in result["invoices"]}
        wrong = [m.split(":")[0] for m in s.mismatches if ":" in m and not m.startswith("total")]
        assert all(vendor_of.get(no) in flagged for no in wrong), (jc.edit, s.summary(), flagged)
