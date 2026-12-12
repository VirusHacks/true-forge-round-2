"""The judge-style set (cases/judge): every case must come out right without a model, except the ones whose
whole point is a judgement only the model can make; those must at least be flagged for investigation."""

import asyncio
import json
from pathlib import Path

import pytest

from domains.msme_43bh.score import score_result
from harness.mcp.server import build_server

ROOT = Path(__file__).resolve().parents[1]
CASES = sorted(p.name for p in (ROOT / "cases/judge").glob("J*"))
NEEDS_THE_MODEL = {"J05"}          # an objection email: the first pass flags it, the model must judge it


def _floor_in(cases_root: Path, case_rel: str) -> tuple[dict, dict]:
    """start_case, keep every first-pass draft as it is, compute and verify: what the harness does with no model."""
    server = build_server(ROOT / "domains/msme_43bh/domain.yaml", cases_root)
    start = json.loads(server.open_case(f"{case_rel}/case"))

    def call(name, **args):
        return "".join(getattr(c, "text", "") for c in asyncio.run(server.call_tool(name, args)).content)

    for vid in start["flagged_for_investigation"]:
        pack = call("get_context_pack", entity_id=vid)
        draft = pack.split("## Draft facts from the first pass (check and correct)\n")[1].split("\n\n## Flags")[0]
        assert not call("record_facts", entity_id=vid, facts_json=draft).startswith("Rejected")
    call("compute_review")
    verified = json.loads(call("verify_findings"))
    return start, json.loads(Path(verified["result_file"]).read_text())


def _floor(case: str) -> tuple[dict, dict]:
    return _floor_in(ROOT / "cases", f"judge/{case}")


def test_the_set_exists():
    assert len(CASES) >= 12


@pytest.mark.parametrize("case", CASES)
def test_judge_case(case):
    start, result = _floor(case)
    s = score_result(result, ROOT / "cases/judge" / case / "card.yaml")
    if case in NEEDS_THE_MODEL:
        assert start["flagged_for_investigation"], "a judgement case must be sent to the model"
    else:
        assert s.passed, s.summary()
