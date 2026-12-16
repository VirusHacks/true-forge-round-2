"""Self-starting runner for `make testset`: auto-starts any stopped service (TrueForge, MCP harness,
Finance Router), runs `agent.setup_trueforge` if agents/MCP are missing, executes the 15-case live
test set (`G1-G3` + `J01-J12`), prints the scored report, and cleanly stops only the services it started.

Usage:
  uv run python -m harness.eval.run_testset
  uv run python -m harness.eval.run_testset --agent msme-review-routed
  uv run python -m harness.eval.run_testset --cases samples/G2:1 judge/J05:1
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CASES = [
    "samples/G1:1", "samples/G2:1", "samples/G3:1",
    "judge/J01:1", "judge/J03:1", "judge/J05:1", "judge/J06:1",
    "judge/J07:1", "judge/J08:1", "judge/J09:1",
]


def load_dotenv(path: Path) -> None:
    """Populate os.environ from a simple KEY=VALUE .env file without overriding existing vars."""
    if not path.exists():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip("'\"")
        if k and k not in os.environ:
            os.environ[k] = v


def http_get_json(url: str, timeout: float = 2.5) -> tuple[int, dict | list | None]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            body = r.read().decode("utf-8", errors="replace")
            try:
                return r.status, json.loads(body) if body else None
            except json.JSONDecodeError:
                return r.status, None
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception:
        return 0, None


def wait_until_up(name: str, url: str, timeout_s: float, proc: subprocess.Popen | None = None,
                  log_path: Path | None = None) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        code, _ = http_get_json(url, timeout=2.0)
        if code == 200:
            return
        if proc is not None and proc.poll() is not None:
            tail = ""
            if log_path and log_path.exists():
                tail = "\n" + "\n".join(log_path.read_text(errors="replace").splitlines()[-15:])
            raise RuntimeError(f"{name} exited early (code {proc.returncode}).{tail}")
        time.sleep(1.0)
    raise TimeoutError(f"Timed out after {int(timeout_s)}s waiting for {name} at {url}")


def _spawn(cmd: list[str], env: dict[str, str], log_path: Path) -> subprocess.Popen:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "wb") as fh:
        return subprocess.Popen(
            cmd, cwd=str(ROOT), env=env, stdout=fh, stderr=subprocess.STDOUT, start_new_session=True,
        )


def _stop_all(procs: list[tuple[str, subprocess.Popen]]) -> None:
    for name, proc in reversed(procs):
        if proc.poll() is not None:
            continue
        print(f"[testset] stopping auto-started {name} (pid {proc.pid})...", flush=True)
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except ProcessLookupError:
            continue
        try:
            proc.wait(timeout=6)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)


def ensure_services(
    tf_url: str,
    mcp_url: str,
    router_url: str,
    agent: str,
    start_router: bool = True,
) -> list[tuple[str, subprocess.Popen]]:
    """Ensure TrueForge, Harness MCP, and (optionally) Finance Router are running and configured."""
    started: list[tuple[str, subprocess.Popen]] = []
    logs_dir = ROOT / "runs"
    base_env = dict(os.environ)

    # 1. TrueForge (:8790)
    if http_get_json(f"{tf_url}/api/v1/agents")[0] != 200:
        tf_env = {
            **{k: v for k, v in base_env.items() if k not in ("DAYTONA_API_URL", "DAYTONA_SERVER_URL")},
            "OUTBOUND_URL_ALLOWED_HOSTS": '["localhost","127.0.0.1"]',
            "MODEL_HTTP_MAX_RETRIES": "6",
            "MODEL_HTTP_BODY_TIMEOUT_MS": "900000",
            "MODEL_HTTP_HEADERS_TIMEOUT_MS": "900000",
        }
        log_path = logs_dir / "testset-trueforge.log"
        print(f"[testset] TrueForge not running at {tf_url} — starting automatically ({log_path})...", flush=True)
        proc = _spawn(["npx", "-y", "@truefoundry/trueforge@0.189.0"], tf_env, log_path)
        started.append(("TrueForge", proc))
        wait_until_up("TrueForge", f"{tf_url}/api/v1/agents", timeout_s=120, proc=proc, log_path=log_path)
        print(f"[testset] TrueForge ready at {tf_url}", flush=True)
    else:
        print(f"[testset] TrueForge already running at {tf_url}", flush=True)

    # 2. Harness MCP (:8765)
    if http_get_json(f"{mcp_url}/api/health")[0] != 200:
        log_path = logs_dir / "testset-mcp.log"
        print(f"[testset] Harness MCP not running at {mcp_url} — starting automatically ({log_path})...", flush=True)
        port = mcp_url.rsplit(":", 1)[-1].split("/", 1)[0]
        proc = _spawn([sys.executable, "-m", "harness.mcp.server", "--port", port], base_env, log_path)
        started.append(("Harness MCP", proc))
        wait_until_up("Harness MCP", f"{mcp_url}/api/health", timeout_s=30, proc=proc, log_path=log_path)
        print(f"[testset] Harness MCP ready at {mcp_url}", flush=True)
    else:
        print(f"[testset] Harness MCP already running at {mcp_url}", flush=True)

    # 3. Finance Router (:8780)
    if start_router and http_get_json(f"{router_url}/health")[0] != 200:
        log_path = logs_dir / "testset-router.log"
        print(f"[testset] Finance Router not running at {router_url} — starting automatically ({log_path})...",
              flush=True)
        proc = _spawn([sys.executable, "-m", "harness.router.server"], base_env, log_path)
        started.append(("Finance Router", proc))
        wait_until_up("Finance Router", f"{router_url}/health", timeout_s=20, proc=proc, log_path=log_path)
        print(f"[testset] Finance Router ready at {router_url}", flush=True)
    elif start_router:
        print(f"[testset] Finance Router already running at {router_url}", flush=True)

    # 4. Configure TrueForge providers, MCP connector, and agents if missing
    _, agents_body = http_get_json(f"{tf_url}/api/v1/agents")
    _, mcps_body = http_get_json(f"{tf_url}/api/v1/settings/mcp-servers")
    agent_names = {a.get("name") for a in (agents_body or {}).get("data", []) if isinstance(a, dict)}
    mcp_names = {m.get("name") for m in (mcps_body or {}).get("data", []) if isinstance(m, dict)}
    if agent not in agent_names or "msme-harness" not in mcp_names:
        print(f"[testset] configuring TrueForge (agent={agent}, MCP=msme-harness)...", flush=True)
        subprocess.run(
            [sys.executable, "-m", "agent.setup_trueforge", "--with-watch", "--deferred"],
            cwd=str(ROOT), env=base_env, check=True,
        )

    return started


def main() -> None:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser(description="Auto-start services if down, run the live test set, and print the score.")
    ap.add_argument("--agent", default=os.environ.get("AGENT", "msme-review"),
                    help="TrueForge agent name (default: msme-review; e.g. msme-review-routed)")
    ap.add_argument("--mcp", default=os.environ.get("HARNESS_URL", "http://127.0.0.1:8765"))
    ap.add_argument("--trueforge", default=os.environ.get("TRUEFORGE_BASE_URL", "http://localhost:8790"))
    ap.add_argument("--router", default=os.environ.get("ROUTER_URL", "http://127.0.0.1:8780"))
    ap.add_argument("--out", default="")
    ap.add_argument("--cases", nargs="+", default=DEFAULT_CASES, help="case:repeats list")
    ap.add_argument("--keep-alive", action="store_true", help="Leave auto-started services running after exit")
    ap.add_argument("--check-only", action="store_true", help="Only verify/start services without calling models")
    args = ap.parse_args()

    out_path = args.out or str(ROOT / f"runs/testset-{datetime.now().strftime('%Y%m%d-%H%M')}.jsonl")
    started: list[tuple[str, subprocess.Popen]] = []
    try:
        started = ensure_services(
            tf_url=args.trueforge.rstrip("/"),
            mcp_url=args.mcp.rstrip("/"),
            router_url=args.router.rstrip("/"),
            agent=args.agent,
            start_router=True,
        )
        if args.check_only:
            print("[testset] all services healthy and configured (--check-only).", flush=True)
            return

        print(f"[testset] running {len(args.cases)} case(s) on agent={args.agent} → {out_path}", flush=True)
        subprocess.run(
            [sys.executable, "-m", "harness.eval.bench", *args.cases,
             "--agent", args.agent, "--mcp", args.mcp, "--out", out_path],
            cwd=str(ROOT), env=dict(os.environ), check=True,
        )
        subprocess.run(
            [sys.executable, "-m", "harness.eval.report", out_path],
            cwd=str(ROOT), env=dict(os.environ), check=True,
        )
    finally:
        if started and not args.keep_alive:
            _stop_all(started)


if __name__ == "__main__":
    main()
