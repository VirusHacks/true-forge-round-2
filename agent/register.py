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
WATCH_AGENT = "msme-due-watch"
MCP = "msme-harness"
SKILL = "msme-rulebook"
DESCRIPTION = "Investigates MSME supplier dues and the s.37(2)(g) disallowance, with an approval-gated action."
WATCH_DESCRIPTION = "Read-only scheduled watcher for upcoming MSME 45-day dues, s.16 exposure, and MSME-1 alerts."
CORE_PRELOAD_TOOLS = ["start_case", "get_context_pack", "record_facts", "compute_review", "verify_findings"]


def api(method: str, path: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(BASE + path, method=method, headers={"Content-Type": "application/json"},
                                 data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}")


def spec(model: str, skill_url: str | None = None, deferred: bool = False,
         instructions: str = "instructions.md") -> dict:
    """--skill-url (a public GitHub repo holding skills/msme-rulebook) switches on the sandbox and the skill.
    --deferred enables selective deferred tool loading (core tools preloaded, expand & release loaded on demand)."""
    sandbox = {"enabled": True, "environment_name": "trueforge-sandbox-env"} if skill_url else {"enabled": False}
    mcp_entry = {"name": MCP, "require_approval_for_tools": ["release_payment_batch", "file_return"],
                 "preload": not deferred, **({"preload_tools": CORE_PRELOAD_TOOLS} if deferred else {})}
    return {
        "model": {"type": "fixed", "name": model, "params": {"temperature": 0.1}},
        "instructions": (HERE / instructions).read_text(),
        "mcp_servers": [mcp_entry],
        **({"skills": [{"name": SKILL}]} if skill_url else {}),
        "config": {"sandbox": sandbox, "generative_ui": {"enabled": True},
                   "ask_user_questions": {"enabled": False}, "dynamic_sub_agents": {"enabled": True},
                   # The main thread gathers one reply per supplier; at the 100-supplier limit that can outgrow the
                   # context, so TrueForge compacts it past 80K input tokens (never reached on normal cases).
                   "context_management": {"compaction": {"enabled": True,
                                                         "trigger": {"type": "input_tokens", "value": 80000}}},
                   "iteration_limit": 60},
    }


def watch_spec(model: str) -> dict:
    """Strictly read-only scheduled watch agent: write/approval tools disabled at the TrueForge layer."""
    return {
        "model": {"type": "fixed", "name": model, "params": {"temperature": 0.1}},
        "instructions": (HERE / "watch_instructions.md").read_text(),
        "mcp_servers": [{
            "name": MCP,
            "enable_tools": ["@read-only"],
            "disable_tools": ["release_payment_batch", "file_return", "record_facts"],
            "preload": False,
            "preload_tools": ["start_case", "compute_review"],
        }],
        "config": {"sandbox": {"enabled": False}, "generative_ui": {"enabled": True},
                   "ask_user_questions": {"enabled": False}, "dynamic_sub_agents": {"enabled": False},
                   "iteration_limit": 15},
    }


def _upsert_agent(name: str, description: str, manifest: dict, existing: dict, note: str) -> None:
    if name in existing:
        api("PUT", f"/api/v1/agents/{existing[name]['id']}", {"description": description, "manifest": manifest})
        print(f"updated agent {name} ({note})")
    else:
        api("POST", "/api/v1/agents", {"name": name, "description": description, "manifest": manifest})
        print(f"created agent {name} ({note})")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="truefoundry/deepseek-v4-1-flash")
    ap.add_argument("--mcp-url", default="http://127.0.0.1:8765/mcp")
    ap.add_argument("--skill-url", help="public GitHub repo with skills/msme-rulebook (turns on the sandbox)")
    ap.add_argument("--skill-ref", default="main")
    ap.add_argument("--agent", default=AGENT, help="agent name (e.g. msme-review-skills for the sandbox variant)")
    ap.add_argument("--deferred", action="store_true", help="defer expand and release_payment_batch tool schemas")
    ap.add_argument("--with-watch", action="store_true", help="also register the read-only msme-due-watch agent")
    ap.add_argument("--instructions", default="instructions.md", help="instructions file in agent/")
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
    note = args.model + (", skill + sandbox" if args.skill_url else "") + (", deferred" if args.deferred else "")
    manifest = spec(args.model, args.skill_url, args.deferred, args.instructions)
    _upsert_agent(args.agent, DESCRIPTION, manifest, existing, note)
    if args.with_watch:
        _upsert_agent(WATCH_AGENT, WATCH_DESCRIPTION, watch_spec(args.model), existing, f"{args.model}, read-only")
        # A weekly due-date watch, registered PAUSED: it would load the shared harness's case, so it must never
        # fire during a live review. Turn it on in TrueForge's Schedules page when the harness is not in use.
        schedule = {"agent_name": WATCH_AGENT, "name": "msme-weekly-watch",
                    "manifest": {"task": "Run the weekly MSME due-date watch on the loaded case.",
                                 "cron": "0 9 * * 1", "timezone": "Asia/Kolkata", "status": "paused"}}
        current = {x["name"]: x for x in api("GET", "/api/v1/schedules").get("data", [])}
        if "msme-weekly-watch" in current:
            api("PUT", f"/api/v1/schedules/{current['msme-weekly-watch']['id']}",
                {"name": schedule["name"], "manifest": schedule["manifest"]})
        else:
            api("POST", "/api/v1/schedules", schedule)
        print("schedule msme-weekly-watch (paused, Mondays 09:00 IST)")


if __name__ == "__main__":
    main()
