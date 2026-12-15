"""`make score`: saved live facts replay exact through the rules, and a tampered fact is caught."""
import importlib
import json
from pathlib import Path

import yaml

from harness.eval.score_offline import DEFAULT_DIR, replay

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = yaml.safe_load((ROOT / "domains/msme_43bh/domain.yaml").read_text())
PLUGIN = importlib.import_module(DOMAIN["plugin"])
SCORER = importlib.import_module(DOMAIN["scorer"])


def _saved(case: str) -> dict:
    return json.loads(next(DEFAULT_DIR.glob(f"{case.replace('/', '__')}__*.json")).read_text())


def test_saved_g2_facts_replay_exact():
    saved = _saved("samples/G2")
    s, err = replay(saved["case"], saved["facts"], DOMAIN, PLUGIN, SCORER)
    assert not err and s.passed, s.summary()


def test_dropping_the_objection_the_agent_found_is_caught():
    saved = _saved("samples/G2")
    facts = saved["facts"]
    assert facts["V04"]["objections"], "G2's saved run should hold the objection on D1"
    facts["V04"]["objections"] = []
    s, _ = replay(saved["case"], facts, DOMAIN, PLUGIN, SCORER)
    assert not s.passed and not s.totals_correct


def test_the_saved_set_covers_every_case_in_the_test_set():
    cases = {json.loads(f.read_text())["case"] for f in DEFAULT_DIR.glob("*.json")}
    expected = {"samples/G1", "samples/G2", "samples/G3", "base", "hard", "hard-2", "redteam/R1",
                *(f"judge/J{n:02d}" for n in range(1, 13))}
    assert expected <= cases
