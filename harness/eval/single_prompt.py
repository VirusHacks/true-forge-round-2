"""Rung L0 of the benchmark ladder: "just use the AI". One TrueForge call, no tools, no harness.

Everything goes into one message: the rulebook, every CSV row, every document's text and every email.
The model must answer with JSON for every record. Every call still goes through TrueForge.

  python -m harness.eval.single_prompt CASE_DIR CARD [--model google-gemini/gemini-3-5-flash-lite]
"""

import argparse
import importlib
import json
import os
import re
import time
from pathlib import Path

import yaml
from trueforge_sdk import TrueForge

from harness.ingest.reader import load_case

ROOT = Path(__file__).resolve().parents[2]

OUTPUT_SPEC = """Answer with ONLY a JSON object, no prose, in exactly this shape:
{"disallowed_total": int, "tax_effect": int,
 "invoices": [{"invoice_no": str, "status": "ALLOWED|PARTLY_DISALLOWED|DISALLOWED|CAPITAL|OUT_OF_SCOPE|HELD",
               "reason": str or null, "disallowed_amount": int,
               "citations": [{"doc_id": str, "page": int or null, "row": str or null, "quote": str or null}]}]}
Include every invoice in ledger.csv whose date is inside the tax year. Reasons use the codes in the rulebook."""


def build_prompt(case_dir: Path, domain: dict, rules: str) -> str:
    case = load_case(case_dir, domain)
    parts = [f"# Rulebook\n{rules}", f"# case.yaml\n{yaml.safe_dump(case.config, sort_keys=False)}"]
    for name in domain["input"]["tables"]:
        parts.append(f"# {name}\n{(case_dir / name).read_text()}")
    for doc in case.documents.values():
        parts.append(f"# {doc.doc_id}\n{doc.text.strip()}")
    parts.append(f"# Output\n{OUTPUT_SPEC}")
    return "\n\n".join(parts)


def run(case_dir: Path, card: Path, model: str, domain_path: Path) -> dict:
    domain = yaml.safe_load(domain_path.read_text())
    rules = (domain_path.parent / "skill" / "RULES.md").read_text()
    prompt = build_prompt(case_dir, domain, rules)
    client = TrueForge(base_url=os.environ.get("TRUEFORGE_BASE_URL", "http://localhost:8790"), timeout=900)
    spec = {"model": {"type": "fixed", "name": model, "params": {"temperature": 0, "max_tokens": 64000}},
            "instructions": "You are an accountant applying a rulebook exactly. Reply with JSON only.",
            "config": {"dynamic_sub_agents": {"enabled": False}, "ask_user_questions": {"enabled": False},
                       "generative_ui": {"enabled": False}}}
    started = time.time()
    session = client.sessions.create(agent={"spec": spec})
    turn = client.sessions.create_turn(session_id=session.data.id,
                                       input=[{"type": "user.message", "content": prompt}],
                                       request_options={"timeout_in_seconds": 900})
    state = turn.data.state
    while getattr(state, "status", None) == "running":
        time.sleep(5)
        state = client.sessions.get_turn(session_id=session.data.id, turn_id=turn.data.id).data.state
    text = getattr(getattr(state, "output", None), "content", None) or ""
    metrics = getattr(state, "metrics", None)
    record = {"rung": "L0", "model": model, "case": str(case_dir), "seconds": round(time.time() - started, 1),
              "prompt_chars": len(prompt), "status": getattr(state, "status", None),
              "metrics": metrics.model_dump() if hasattr(metrics, "model_dump") else metrics,
              "error": getattr(state, "message", None)}
    match = re.search(r"\{.*\}", text, re.S)
    try:
        result = json.loads(match.group(0)) if match else {}
    except json.JSONDecodeError:
        result = {}
    scorer = importlib.import_module(domain["scorer"])
    s = scorer.score_result(result, card, case_dir)
    record.update(accuracy=round(s.accuracy, 4), totals_correct=s.totals_correct,
                  citation_coverage=round(s.citation_coverage, 4), parsed=bool(result),
                  answered=len(result.get("invoices", [])), summary=s.summary().splitlines()[0])
    return record


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("case")
    ap.add_argument("card")
    ap.add_argument("--model", default="google-gemini/gemini-3-5-flash-lite")
    ap.add_argument("--domain", default=str(ROOT / "domains/msme_43bh/domain.yaml"))
    ap.add_argument("--out", default=str(ROOT / "runs/bench.jsonl"))
    args = ap.parse_args()
    rec = run(Path(args.case), Path(args.card), args.model, Path(args.domain))
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "a") as f:
        f.write(json.dumps(rec, default=str) + "\n")
    print(json.dumps(rec, default=str, indent=1))


if __name__ == "__main__":
    main()
