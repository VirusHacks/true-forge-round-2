"""Register (or update) the MCP server and the agent in a TrueForge instance. Idempotent.

  python agent/register.py [--model truefoundry/deepseek-v4-1-flash] [--mcp-url http://127.0.0.1:8765/mcp]
                           [--skill-url https://github.com/<org>/<public-repo> --skill-ref main]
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
SKILL = "msme-rulebook"
DESCRIPTION = "Investigates MSME supplier dues and the s.37(2)(g) disallowance, with an approval-gated payment."


def api(method: str, path: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(BASE + path, method=method, headers={"Content-Type": "application/json"},
                                 data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}")


def spec(model: str, skill_url: str | None = None) -> dict:
    """--skill-url (a public GitHub repo holding skills/msme-rulebook) switches on the sandbox and the skill."""
    sandbox = {"enabled": True, "environment_name": "trueforge-sandbox-env"} if skill_url else {"enabled": False}
    return {
        "model": {"type": "fixed", "name": model, "params": {"temperature": 0.1}},
        "instructions": (HERE / "instructions.md").read_text(),
        "mcp_servers": [{"name": MCP, "require_approval_for_tools": ["release_payment_batch"], "preload": True}],
        **({"skills": [{"name": SKILL}]} if skill_url else {}),
        "config": {"sandbox": sandbox, "generative_ui": {"enabled": True},
                   "ask_user_questions": {"enabled": True}, "dynamic_sub_agents": {"enabled": True},
                   "iteration_limit": 60},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="truefoundry/deepseek-v4-1-flash")
    ap.add_argument("--mcp-url", default="http://127.0.0.1:8765/mcp")
    ap.add_argument("--skill-url", help="public GitHub repo with skills/msme-rulebook (turns on the sandbox)")
    ap.add_argument("--skill-ref", default="main")
    ap.add_argument("--agent", default=AGENT, help="agent name (e.g. msme-review-skills for the sandbox variant)")
    args = ap.parse_args()
    if args.skill_url:
        api("PUT", "/api/v1/settings/skills", {"manifest": {
            "type": "git", "name": SKILL, "url": args.skill_url, "ref": args.skill_ref,
            "path": "skills/msme-rulebook",
            "description": "Evidence rules for MSME payment reviews: certificates, purchase orders, objections."}})
    token = os.environ.get("MCP_TOKEN")              # the harness checks it; TrueForge stores it redacted
    api("PUT", "/api/v1/settings/mcp-servers", {"manifest": {
        "type": "remote", "name": MCP, "url": args.mcp_url,
        **({"auth": {"type": "header", "headers": {"Authorization": f"Bearer {token}"}}} if token else {}),
        "description": "MSME supplier-liability harness: evidence graph, context packs, grounded facts, "
                       "deterministic rules, verification and a hash-gated payment action."}})
    existing = {a["name"]: a for a in api("GET", "/api/v1/agents").get("data", [])}
    body = {"manifest": spec(args.model, args.skill_url)}
    name = args.agent
    if name in existing:
        api("PUT", f"/api/v1/agents/{existing[name]['id']}", {"description": DESCRIPTION, **body})
        print(f"updated agent {name} ({args.model}{', skill + sandbox' if args.skill_url else ''})")
    else:
        api("POST", "/api/v1/agents", {"name": name, "description": DESCRIPTION, **body})
        print(f"created agent {name} ({args.model}{', skill + sandbox' if args.skill_url else ''})")


if __name__ == "__main__":
    main()
