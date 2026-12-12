"""Register (or update) the MCP server and the agent in a TrueForge instance. Idempotent.

  python agent/register.py [--model google-gemini/gemini-3-5-flash-lite] [--mcp-url http://127.0.0.1:8765/mcp]
"""

import argparse
import json
import os
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = os.environ.get("TRUEFORGE_BASE_URL", "http://localhost:8790")
AGENT = "msme-review"
MCP = "msme-harness"
DESCRIPTION = "Investigates MSME supplier dues and the s.37(2)(g) disallowance, with an approval-gated payment."


def api(method: str, path: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(BASE + path, method=method, headers={"Content-Type": "application/json"},
                                 data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}")


def spec(model: str) -> dict:
    return {
        "model": {"type": "fixed", "name": model, "params": {"temperature": 0.1}},
        "instructions": (HERE / "instructions.md").read_text(),
        "mcp_servers": [{"name": MCP, "require_approval_for_tools": ["release_payment_batch"], "preload": True}],
        "config": {"sandbox": {"enabled": False}, "generative_ui": {"enabled": True},
                   "ask_user_questions": {"enabled": True}, "dynamic_sub_agents": {"enabled": True},
                   "iteration_limit": 60},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="google-gemini/gemini-3-5-flash-lite")
    ap.add_argument("--mcp-url", default="http://127.0.0.1:8765/mcp")
    args = ap.parse_args()
    api("PUT", "/api/v1/settings/mcp-servers", {"manifest": {
        "type": "remote", "name": MCP, "url": args.mcp_url,
        "description": "MSME supplier-liability harness: evidence graph, context packs, grounded facts, "
                       "deterministic rules, verification and a hash-gated payment action."}})
    existing = {a["name"]: a for a in api("GET", "/api/v1/agents").get("data", [])}
    body = {"manifest": spec(args.model)}
    if AGENT in existing:
        api("PUT", f"/api/v1/agents/{existing[AGENT]['id']}", {"description": DESCRIPTION, **body})
        print(f"updated agent {AGENT} ({args.model})")
    else:
        api("POST", "/api/v1/agents", {"name": AGENT, "description": DESCRIPTION, **body})
        print(f"created agent {AGENT} ({args.model})")


if __name__ == "__main__":
    main()
