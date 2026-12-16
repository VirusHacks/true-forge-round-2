"""Go / no-go before a live demo. Every check prints PASS or FAIL with the fix; exit code 1 if any fails.

  python -m agent.demo_check            # TrueForge, agent config, MCP auth, the app, the no-model suites
"""

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

TRUEFORGE = os.environ.get("TRUEFORGE_BASE_URL", "http://localhost:8790")
HARNESS = os.environ.get("HARNESS_URL", "http://127.0.0.1:8765")
ROUTER = os.environ.get("ROUTER_URL", "http://127.0.0.1:8780")
WEB = os.environ.get("WEB_URL", "http://localhost:3000")
AGENT = "msme-review"


def get(url: str, method: str = "GET", body: dict | None = None) -> tuple[int, dict | str]:
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read()
            try:
                return r.status, json.loads(raw or b"{}")
            except json.JSONDecodeError:
                return r.status, raw.decode(errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")
    except OSError as e:
        return 0, str(e)


def signed_out(code: int, body: dict | str) -> bool:
    """The harness's sign-in gate: HTTP 401 with {"auth": true} (sign-in on, and this check has no account)."""
    if code != 401:
        return False
    try:
        return bool((json.loads(body) if isinstance(body, str) else body).get("auth"))
    except (ValueError, AttributeError):
        return False


def main() -> None:
    results: list[tuple[bool, str, str]] = []

    def check(ok: bool, what: str, fix: str = "") -> None:
        results.append((ok, what, fix))
        print(f"{'PASS' if ok else 'FAIL'}  {what}" + ("" if ok else f"\n      fix: {fix}"))

    code, _ = get(f"{TRUEFORGE}/api/v1/agents")
    check(code == 200, f"TrueForge answers at {TRUEFORGE}", "make trueforge (or docker compose up -d)")
    agents = {a["name"]: a for a in (_ if code == 200 and isinstance(_, dict) else {}).get("data", [])}
    agent = agents.get(AGENT, {})
    manifest = agent.get("manifest") or {}
    check(bool(agent), f"agent {AGENT} is registered", "make register")
    servers = manifest.get("mcp_servers") or []
    for action in ("release_payment_batch", "file_return"):
        gated = any(action in (s.get("require_approval_for_tools") or []) for s in servers)
        check(gated, f"{action} needs a person's approval", "make register")
    asks = ((manifest.get("config") or {}).get("ask_user_questions") or {}).get("enabled")
    check(agent and not asks, "the agent holds instead of asking questions (a judged run allows only approvals)",
          "make register (this registration predates the change)")
    model = (manifest.get("model") or {}).get("name", "?")
    check(model != "?", f"model: {model}", "make register MODEL=truefoundry/deepseek-v4-1-flash")
    check("msme-ocr" in agents, "TrueForge Vision OCR agent (msme-ocr) is registered", "make configure")
    check("msme-review-routed" in agents, "Finance-routed agent (msme-review-routed) is registered", "make configure")
    sb_code, _ = get(f"{TRUEFORGE}/api/v1/settings/sandbox-providers")
    if sb_code == 200 or "msme-review-skills" in agents:
        check("msme-review-skills" in agents, "Git-backed rulebook skill agent (msme-review-skills) is registered",
              "make configure")
    check("msme-due-watch" in agents, "Read-only scheduled watcher (msme-due-watch) is registered", "make configure")

    code, mcps = get(f"{TRUEFORGE}/api/v1/settings/mcp-servers")
    harness = next((m for m in (mcps.get("data", mcps) if isinstance(mcps, dict) else [])
                    if isinstance(m, dict) and m.get("name") == "msme-harness"), {})
    status = (harness.get("auth_status") or {}).get("status")
    check(status in ("authenticated", "not_required"), f"TrueForge can reach the harness MCP server ({status})",
          "start the harness (make mcp) with MCP_TOKEN set, then make register")
    code, _ = get(f"{HARNESS}/mcp", "POST", {})
    check(code == 401, "the MCP tools refuse calls without the token", "set MCP_TOKEN before starting the harness")
    code, cases = get(f"{HARNESS}/api/cases")
    if signed_out(code, cases):     # DATABASE_URL set: /api/* answers, but only to a signed-in user
        check(True, "the harness answers /api/cases (sign-in is on: it asks this check to sign in first)")
    else:
        check(code == 200 and isinstance(cases, list) and len(cases) >= 3,
              f"the harness lists {len(cases) if isinstance(cases, list) else 0} cases", "make mcp")
    code, state = get(f"{HARNESS}/api/active-case")
    busy = isinstance(state, dict) and state.get("busy")
    check(not busy, "no review is in progress", "finish it in TrueForge, or load a case with reset in the app")
    code, _ = get(f"{ROUTER}/")
    check(code == 200, f"Finance-Aware Router answers at {ROUTER}", "make router (or docker compose up -d)")
    code, notif = get(f"{HARNESS}/api/notifications")
    if signed_out(code, notif):
        check(True, "operational notifications API answers (sign-in is on: it asks this check to sign in first)")
    else:
        check(code == 200 and isinstance(notif, dict) and "items" in notif,
              f"operational notifications API answers ({notif.get('storage') if isinstance(notif, dict) else 'error'})",
              "make mcp")
    code, _ = get(WEB)
    check(code == 200, f"the app answers at {WEB}", "make web")

    suite = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_breakit.py", "tests/test_judge_set.py",
                            "tests/test_mcp_workflow.py", "tests/test_redteam.py", "tests/test_reworded_injection.py",
                            "tests/test_mutation.py", "tests/test_graph_engineering.py", "tests/test_app_api.py",
                            "tests/test_domain_generality.py", "tests/test_scale_and_recovery.py",
                            "tests/test_router.py", "tests/test_ocr.py", "tests/test_agent_spec.py",
                            "tests/test_hardening.py", "tests/test_auth.py", "tests/test_workspace.py",
                            "tests/test_ops_and_notifications.py"],
                           capture_output=True, text=True)
    last = (suite.stdout.strip().splitlines() or ["no output"])[-1]
    check(suite.returncode == 0, f"no-model suites: {last}", "run them and fix before the demo")

    failed = [r for r in results if not r[0]]
    print(f"\n{'GO' if not failed else 'NO-GO'}: {len(results) - len(failed)} of {len(results)} checks passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
