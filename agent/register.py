"""Register (or update) the MCP server and agents in a TrueForge instance. Idempotent.

  python -m agent.register [--model truefoundry/deepseek-v4-1-flash] [--mcp-url http://127.0.0.1:8765/mcp]
                           [--skill-url https://github.com/<org>/<public-repo> --skill-ref main]
                           [--deferred] [--with-watch] [--with-routed] [--with-ocr]
"""

import argparse
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = os.environ.get("TRUEFORGE_BASE_URL", "http://localhost:8790")
AGENT = "msme-review"
ROUTED_AGENT = "msme-review-routed"
SKILLS_AGENT = "msme-review-skills"
OCR_AGENT = "msme-ocr"
WATCH_AGENT = "msme-due-watch"
MCP = "msme-harness"
SKILL = "msme-rulebook"
DEFAULT_SKILL_URL = "https://github.com/VirusHacks/true-forge-round-2"
DESCRIPTION = "Investigates MSME supplier dues and s.37(2)(g) disallowance, with dual approval-gated actions."
ROUTED_DESCRIPTION = "Finance-routed MSME investigator (SA 320 materiality, risk class, Vision & refusal escalation)."
SKILLS_DESCRIPTION = "MSME investigator with Git-backed msme-rulebook TrueForge Skill and sandbox."
OCR_DESCRIPTION = "TrueForge-native Vision OCR transcriber for scanned financial PDFs and photographed certificates."
WATCH_DESCRIPTION = "Read-only scheduled watcher for upcoming MSME 45-day dues, s.16 exposure, and MSME-1 alerts."
CORE_PRELOAD_TOOLS = ["start_case", "get_context_pack", "record_facts", "compute_review", "verify_findings"]
APPROVAL_PRELOAD_TOOLS = [*CORE_PRELOAD_TOOLS, "release_payment_batch", "file_return"]


def api(method: str, path: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(BASE + path, method=method, headers={"Content-Type": "application/json"},
                                 data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}")


def spec(model: str, skill_url: str | None = None, deferred: bool = False,
         instructions: str = "instructions.md", preload_tools: list[str] | None = None) -> dict:
    """--skill-url (a public GitHub repo holding skills/msme-rulebook) switches on the sandbox and the skill.
    --deferred enables selective deferred tool loading (core tools preloaded, secondary tools loaded on demand)."""
    sandbox = {"enabled": True, "environment_name": "trueforge-sandbox-env"} if skill_url else {"enabled": False}
    tools_to_preload = preload_tools if preload_tools is not None else CORE_PRELOAD_TOOLS
    mcp_entry = {"name": MCP, "require_approval_for_tools": ["release_payment_batch", "file_return"],
                 "preload": not deferred, **({"preload_tools": tools_to_preload} if deferred else {})}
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


def ocr_spec(model: str) -> dict:
    """Dedicated Vision OCR agent: runs inside TrueForge Sessions API using native multimodal file attachments."""
    params: dict = {"temperature": 0.0}
    if model.startswith("google-gemini/"):
        params["reasoning_effort"] = "none"
    return {
        "model": {"type": "fixed", "name": model, "params": params},
        "instructions": (
            "You are a verbatim OCR transcriber for Indian financial and compliance documents "
            "(Udyam certificates, purchase orders, amendments, tax invoices, goods receipts). "
            "Transcribe every visible line, table row, date, registration number, GSTIN, NIC code, "
            "signature block, stamp, and footer exactly as printed. Never summarize, invent, or "
            "interpret. Reply with only [[ILLEGIBLE]] if the scan is blank or unreadable."
        ),
        "mcp_servers": [],
        "config": {"sandbox": {"enabled": False}, "generative_ui": {"enabled": False},
                   "ask_user_questions": {"enabled": False}, "dynamic_sub_agents": {"enabled": False},
                   "iteration_limit": 2},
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
    ap.add_argument("--deferred", action="store_true", help="defer secondary tool schemas (expand, trace_figure)")
    ap.add_argument("--with-watch", action="store_true", help="also register the read-only msme-due-watch agent")
    ap.add_argument("--with-routed", action="store_true", help="also register msme-review-routed on harness-router")
    ap.add_argument("--with-skills", action="store_true",
                    help="also register Git-backed msme-rulebook skill + msme-review-skills agent")
    ap.add_argument("--with-ocr", action="store_true", help="also register the TrueForge Vision OCR agent (msme-ocr)")
    ap.add_argument("--ocr-model", default=os.environ.get("HARNESS_OCR_MODEL", "truefoundry/claude-haiku-5-5"))
    ap.add_argument("--instructions", default="instructions.md", help="instructions file in agent/")
    args = ap.parse_args()
    effective_skill_url = args.skill_url or (
        os.environ.get("SKILL_REPO_URL", DEFAULT_SKILL_URL) if args.with_skills else None
    )
    if effective_skill_url:
        api("PUT", "/api/v1/settings/skills", {"manifest": {
            "type": "git", "name": SKILL, "url": effective_skill_url, "ref": args.skill_ref,
            "path": "skills/msme-rulebook",
            "description": "Evidence rules for MSME payment reviews: certificates, purchase orders, objections."}})
        print(f"skill {SKILL} -> {effective_skill_url} ({args.skill_ref})")
    token = os.environ.get("MCP_TOKEN")              # the harness checks it; TrueForge stores it redacted
    api("PUT", "/api/v1/settings/mcp-servers", {"manifest": {
        "type": "remote", "name": MCP, "url": args.mcp_url,
        **({"auth": {"type": "header", "headers": {"Authorization": f"Bearer {token}"}}} if token else {}),
        "description": "MSME supplier-liability harness: evidence graph, context packs, grounded facts, "
                       "deterministic rules, verification and hash-gated payment & MSME-1 actions."}})
    existing = {a["name"]: a for a in api("GET", "/api/v1/agents").get("data", [])}
    note = args.model + (", skill + sandbox" if args.skill_url else "") + (", deferred" if args.deferred else "")
    manifest = spec(args.model, args.skill_url, args.deferred, args.instructions,
                    preload_tools=APPROVAL_PRELOAD_TOOLS if args.deferred else None)
    _upsert_agent(args.agent, DESCRIPTION, manifest, existing, note)
    if args.with_routed:
        routed_manifest = spec("harness/harness-router", deferred=True, instructions=args.instructions,
                               preload_tools=APPROVAL_PRELOAD_TOOLS)
        _upsert_agent(ROUTED_AGENT, ROUTED_DESCRIPTION, routed_manifest, existing,
                      "harness/harness-router, deferred")
    if args.with_skills and args.agent != SKILLS_AGENT and effective_skill_url:
        skills_manifest = spec(args.model, effective_skill_url, deferred=args.deferred,
                               instructions=args.instructions,
                               preload_tools=APPROVAL_PRELOAD_TOOLS if args.deferred else None)
        try:
            _upsert_agent(SKILLS_AGENT, SKILLS_DESCRIPTION, skills_manifest, existing,
                          f"{args.model}, skill + sandbox" + (", deferred" if args.deferred else ""))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace") if e.fp else ""
            if e.code == 422 and "sandbox provider" in body.lower():
                print(f"skipped agent {SKILLS_AGENT} (no sandbox provider configured; set DAYTONA_API_KEY to enable)")
            else:
                raise
    if args.with_ocr:
        _upsert_agent(OCR_AGENT, OCR_DESCRIPTION, ocr_spec(args.ocr_model), existing, f"{args.ocr_model}, vision OCR")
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
