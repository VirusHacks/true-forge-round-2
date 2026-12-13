"""Rung L1 of the benchmark ladder: "just use TrueForge". A TrueForge agent with TrueForge's own subagents and a
plain file reader over the case, and nothing of ours: no evidence graph, no context packs, no rules engine, no
grounding check, no verification. Same model and rulebook as the harness; same CSV answer and scorer as L0.

  python -m harness.eval.bare CASE_DIR CARD [--model truefoundry/deepseek-v4-1-flash] [--out runs/ladder.jsonl]
"""

import argparse
import importlib
import json
import os
import threading
import time
import urllib.request
from pathlib import Path

import yaml
from mcp.server.mcpserver import MCPServer
from trueforge_sdk import TrueForge

from harness.eval.single_prompt import OUTPUT_SPEC, parse_csv
from harness.ingest.reader import load_case

ROOT = Path(__file__).resolve().parents[2]
CONNECTOR = "case-files"
PAGE = 20000                                      # characters per read; a long ledger is read page by page

INSTRUCTIONS = """You are an accountant reviewing the case in the case-files tools. Apply the rulebook below exactly.
Use list_files to see the case, read_file to read any table, document or email (long files come in pages).
You may start subagents to split the work. Work out every figure yourself.

{rules}

# Final answer
{output}"""


def files_server(case_dir: Path, domain: dict) -> MCPServer:
    """A file reader and nothing else: tables as raw text, documents as their extracted text."""
    case = load_case(case_dir, domain)
    files = {name: (case_dir / name).read_text() for name in domain["input"]["tables"] if (case_dir / name).exists()}
    files["case.yaml"] = (case_dir / "case.yaml").read_text()
    files.update({d.doc_id: d.text for d in case.documents.values()})
    server = MCPServer(name=CONNECTOR, instructions="Read-only access to the files of one case.")

    @server.tool()
    def list_files() -> str:
        """Every file in the case with its size in characters and number of pages for read_file."""
        return "\n".join(f"{n}\t{len(t)} chars\t{-(-len(t) // PAGE) or 1} page(s)" for n, t in sorted(files.items()))

    @server.tool()
    def read_file(path: str, page: int = 1) -> str:
        """The text of one file, PAGE characters at a time (page 1 first)."""
        if path not in files:
            return f"No such file: {path}. Call list_files."
        text, pages = files[path], -(-len(files[path]) // PAGE) or 1
        if not 1 <= page <= pages:
            return f"{path} has {pages} page(s)."
        return f"[{path} page {page} of {pages}]\n" + text[(page - 1) * PAGE: page * PAGE]

    return server


def serve(server: MCPServer, port: int) -> None:
    import uvicorn
    app = server.streamable_http_app(host="127.0.0.1")
    threading.Thread(target=uvicorn.run, args=(app,), kwargs={"host": "127.0.0.1", "port": port,
                                                              "log_level": "warning"}, daemon=True).start()
    time.sleep(1.5)


def run(case_dir: Path, card: Path, model: str, domain_path: Path, port: int) -> dict:
    domain = yaml.safe_load(domain_path.read_text())
    rules = (ROOT / domain["rule_order"]).read_text() + "\n\n" + (ROOT / domain["evidence_rules"]).read_text()
    serve(files_server(case_dir, domain), port)
    client = TrueForge(base_url=os.environ.get("TRUEFORGE_BASE_URL", "http://localhost:8790"), timeout=900)
    req = urllib.request.Request(
        os.environ.get("TRUEFORGE_BASE_URL", "http://localhost:8790") + "/api/v1/settings/mcp-servers", method="PUT",
        headers={"Content-Type": "application/json"},
        data=json.dumps({"manifest": {"type": "remote", "name": CONNECTOR, "url": f"http://127.0.0.1:{port}/mcp",
                                      "description": "Plain read-only file access to one case."}}).encode())
    urllib.request.urlopen(req, timeout=30).read()
    spec = {"model": {"type": "fixed", "name": model, "params": {"temperature": 0.1}},
            "instructions": INSTRUCTIONS.format(rules=rules, output=OUTPUT_SPEC),
            "mcp_servers": [{"name": CONNECTOR}],
            "config": {"dynamic_sub_agents": {"enabled": True}, "ask_user_questions": {"enabled": False},
                       "generative_ui": {"enabled": False}, "sandbox": {"enabled": False},
                       "context_management": {"compaction": {"enabled": True,
                                                             "trigger": {"type": "input_tokens", "value": 80000}}},
                       "iteration_limit": 60}}
    started = time.time()
    session = client.sessions.create(agent={"spec": spec})
    turn = client.sessions.create_turn(session_id=session.data.id,
                                       input=[{"type": "user.message", "content": "Review this case."}],
                                       request_options={"timeout_in_seconds": 900})
    state = turn.data.state
    while getattr(state, "status", None) == "running" and time.time() - started < 1800:
        time.sleep(5)
        state = client.sessions.get_turn(session_id=session.data.id, turn_id=turn.data.id).data.state
    text = getattr(getattr(state, "output", None), "content", None) or ""
    metrics = getattr(state, "metrics", None)
    record = {"rung": "L1-trueforge-only", "model": model, "case": str(case_dir), "session_id": session.data.id,
              "seconds": round(time.time() - started, 1), "status": getattr(state, "status", None),
              "metrics": metrics.model_dump() if hasattr(metrics, "model_dump") else metrics,
              "error": getattr(state, "message", None)}
    result = parse_csv(text)
    raw_dir = ROOT / "runs" / "l1"
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / f"{Path(case_dir).parent.name}-{model.replace('/', '_')}.txt").write_text(text)
    s = importlib.import_module(domain["scorer"]).score_result(result, card, case_dir)
    record.update(accuracy=round(s.accuracy, 4), totals_correct=s.totals_correct, unsafe=len(s.unsafe),
                  answered=len(result.get("invoices", [])), summary=s.summary().splitlines()[0])
    return record


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("case")
    ap.add_argument("card")
    ap.add_argument("--model", default="truefoundry/deepseek-v4-1-flash")
    ap.add_argument("--domain", default=str(ROOT / "domains/msme_43bh/domain.yaml"))
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--out", default=str(ROOT / "runs/ladder.jsonl"))
    args = ap.parse_args()
    rec = run(Path(args.case), Path(args.card), args.model, Path(args.domain), args.port)
    with open(args.out, "a") as f:
        f.write(json.dumps(rec, default=str) + "\n")
    print(json.dumps(rec, default=str, indent=1))


if __name__ == "__main__":
    main()
