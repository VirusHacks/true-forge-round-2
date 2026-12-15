"""The finance-aware harness router: an OpenAI-compatible relay between TrueForge and the model gateway.

TrueForge is configured with one model, `harness-router`, whose base URL is this server. For each chat request the
router asks the harness for each entity's financial risk profile (flag difficulty, risk class, SA 320 monetary
materiality, vision requirement), applies the policy (harness/router/policy.py) with the calibrated table,
rewrites the model, forwards the request, and logs every financial signal + gateway cost.

Provider-diversity failover: a 429/5xx error before any reply prefers stepping up to a DIFFERENT provider
(e.g. zai -> deepseek -> anthropic) and respects vision requirements so scans never fail over to text-only models.
Every model call still goes through TrueForge; this only decides which model serves it.

  python -m harness.router.server [--config config/router.yaml] [--host 127.0.0.1]
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml

from harness.router.policy import Decision, decide

ROOT = Path(__file__).resolve().parents[2]
_lock = threading.Lock()


def load(config_path: Path) -> tuple[dict, dict]:
    cfg = yaml.safe_load(config_path.read_text())
    cal_path = ROOT / cfg.get("calibration_file", "config/router.calibration.json")
    calibration = json.loads(cal_path.read_text()) if cal_path.exists() else {"bands": {}, "main": 0}
    return cfg, calibration


def harness_state(url: str) -> dict:
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/difficulty", timeout=3) as r:
            return json.loads(r.read())
    except Exception:  # noqa: BLE001 - no harness: route on the calibrated default, and say so in the log
        return {"entities": {}, "unreachable": True}


def write_log(path: Path, rec: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock, path.open("a") as f:
        f.write(json.dumps(rec, default=str) + "\n")


def _next_failover_tier(
    ladder: list[dict], current: int, failed_providers: set[str], requires_vision: bool,
) -> int | None:
    """Pick the next eligible tier on 429/5xx: prefer a different provider, respect vision requirement."""
    candidates = [
        i for i in range(current + 1, len(ladder))
        if not requires_vision or ladder[i].get("vision") or not any(m.get("vision") for m in ladder)
    ]
    if not candidates:
        return None
    diverse = [i for i in candidates if (ladder[i].get("provider") or "") not in failed_providers]
    return diverse[0] if diverse else candidates[0]


def make_handler(cfg: dict, calibration: dict, log_path: Path):  # noqa: ANN201
    ladder = cfg["ladder"]
    default_upstream = cfg["upstream"].rstrip("/")
    spend_by_run: dict[str, float] = {}
    spend_lock = threading.Lock()

    def _run_spend(run_key: str | None) -> float:
        if not run_key:
            return 0.0
        with spend_lock:
            return spend_by_run.get(run_key, 0.0)

    def _add_spend(run_key: str | None, cost: float | None) -> None:
        if not run_key or not cost:
            return
        with spend_lock:
            spend_by_run[run_key] = spend_by_run.get(run_key, 0.0) + cost
            if len(spend_by_run) > 256:
                spend_by_run.pop(next(iter(spend_by_run)))

    class Router(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):  # quiet
            pass

        def _send_json(self, status: int, obj: dict) -> None:
            data = json.dumps(obj).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            if self.path.rstrip("/").endswith("/models"):
                return self._send_json(200, {"object": "list", "data": [{"id": "harness-router", "object": "model"}]})
            return self._send_json(200, {
                "ok": True,
                "ladder": [m["name"] for m in ladder],
                "finance_policy": cfg.get("finance_policy") or {},
                "calibration": calibration,
            })

        def do_POST(self):  # noqa: N802
            try:
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                body = json.loads(raw or b"{}")
            except (ValueError, OSError):
                return self._send_json(400, {"error": {"message": "invalid JSON request body"}})
            if not isinstance(body, dict):
                return self._send_json(400, {"error": {"message": "JSON object expected"}})
            dump = os.environ.get("ROUTER_DUMP_DIR")
            if dump and any(m.get("role") == "tool" for m in body.get("messages") or []):
                Path(dump).mkdir(parents=True, exist_ok=True)
                if len(list(Path(dump).iterdir())) < 6:
                    (Path(dump) / f"req{len(list(Path(dump).iterdir())) + 1}.json").write_bytes(raw)
            harness_url = os.environ.get("HARNESS_URL", cfg.get("harness", "http://127.0.0.1:8765"))
            state = harness_state(harness_url)
            run_key = state.get("run") or state.get("case")
            d: Decision = decide(body, ladder, calibration, state, cfg, run_spend_usd=_run_spend(run_key))
            if state.get("unreachable"):
                d.reasons.append("harness unreachable")
            started, attempts = time.time(), []
            failed_providers: set[str] = set()
            auth = self.headers.get("Authorization", "")
            while True:
                tier_cfg = ladder[d.tier]
                body["model"] = d.model_id
                upstream = str(tier_cfg.get("upstream") or default_upstream).rstrip("/")
                tier_auth = auth
                key_env = tier_cfg.get("api_key_env")
                if key_env and (key_val := os.environ.get(key_env)):
                    tier_auth = f"Bearer {key_val.split(',')[0].strip()}"
                req = urllib.request.Request(
                    upstream + self.path,
                    data=json.dumps(body).encode(),
                    method="POST",
                    headers={"Authorization": tier_auth, "Content-Type": "application/json",
                             "User-Agent": "curl/8.7.1"},
                )
                try:
                    resp = urllib.request.urlopen(req, timeout=900)
                    status = resp.status
                    break
                except urllib.error.HTTPError as e:
                    attempts.append(f"{d.model}: HTTP {e.code}")
                    if tier_cfg.get("provider"):
                        failed_providers.add(str(tier_cfg["provider"]))
                    nxt = _next_failover_tier(ladder, d.tier, failed_providers, d.requires_vision)
                    if (e.code == 429 or e.code >= 500) and nxt is not None:
                        d.tier = nxt
                        d.model, d.model_id = ladder[nxt]["name"], ladder[nxt]["id"]
                        d.provider = ladder[nxt].get("provider")
                        d.reasons.append(f"provider error {e.code} → failover to {d.model}")
                        continue
                    resp, status = e, e.code
                    break
                except urllib.error.URLError as e:
                    attempts.append(f"{d.model}: {e.reason}")
                    msg = f"router could not reach the gateway: {e.reason}"
                    return self._send_json(502, {"error": {"message": msg}})
            self.send_response(status)
            for k, v in resp.headers.items():
                if k.lower() not in ("transfer-encoding", "content-length", "connection", "content-encoding"):
                    self.send_header(k, v)
            route_raw = f"{d.model} [{d.risk_class}/{d.materiality}] ({'; '.join(d.reasons)})"
            route = route_raw.replace("→", "->").replace("≈", "~")
            self.send_header("x-harness-route", route.encode("ascii", "replace").decode()[:500])
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            tail = b""
            client_closed = False
            reader = getattr(resp, "read1", resp.read)
            try:
                while chunk := reader(65536):
                    tail = (tail + chunk)[-20000:]
                    try:
                        self.wfile.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
                        self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError):
                        client_closed = True
                        break
            finally:
                resp.close()
            text = tail.decode("utf-8", "ignore")
            try:
                rules_hdr = json.loads(resp.headers.get("x-tfy-applied-rules") or "{}")
            except ValueError:
                rules_hdr = {}
            served = (rules_hdr.get("routing_config") or {}) if isinstance(rules_hdr, dict) else {}
            num = lambda key: re.findall(rf'"{key}"\s*:\s*([0-9.eE+-]+)', text)  # noqa: E731
            cost = float(num("costInUSD")[-1]) if num("costInUSD") else None
            _add_spend(run_key, cost)
            write_log(log_path, {
                "at": datetime.now().isoformat(timespec="seconds"), **d.as_dict(), "status": status,
                "served_by": served.get("resolved_model"), "attempts": attempts,
                "prompt_tokens": int(float(num("prompt_tokens")[-1])) if num("prompt_tokens") else None,
                "completion_tokens": int(float(num("completion_tokens")[-1])) if num("completion_tokens") else None,
                "cost_usd": cost,
                "seconds": round(time.time() - started, 2), "case": state.get("case"), "run": state.get("run"),
            })
            if not client_closed:
                with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                    self.wfile.write(b"0\r\n\r\n")

    return Router


class _RouterHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "config/router.yaml"))
    ap.add_argument("--host", default=os.environ.get("ROUTER_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=None)
    args = ap.parse_args()
    cfg, calibration = load(Path(args.config))
    log_path = ROOT / cfg.get("log", "runs/router/decisions.jsonl")
    port = args.port or int(cfg.get("port", 8780))
    print(f"harness finance router on http://{args.host}:{port} · ladder {[m['name'] for m in cfg['ladder']]} · "
          f"calibration {calibration.get('bands')} main {calibration.get('main')}", flush=True)
    _RouterHTTPServer((args.host, port), make_handler(cfg, calibration, log_path)).serve_forever()


if __name__ == "__main__":
    main()
