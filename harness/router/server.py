"""The harness router: an OpenAI-compatible relay between TrueForge and the model gateway.

TrueForge is configured with one model, `harness-router`, whose base URL is this server. For each chat request the
router asks the harness how hard the entity is, applies the policy (harness/router/policy.py) with the calibrated
table, rewrites the model, forwards the request, and logs the decision with what the gateway reports back: the model
it served, tokens, cost and time. A provider error (429/5xx) before any reply moves the call one step up the ladder.
Every model call still goes through TrueForge; this only decides which model serves it.

  python -m harness.router.server [--config config/router.yaml]
"""

from __future__ import annotations

import argparse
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


def make_handler(cfg: dict, calibration: dict, log_path: Path):  # noqa: ANN201
    ladder = cfg["ladder"]
    upstream = cfg["upstream"].rstrip("/")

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
            return self._send_json(200, {"ok": True, "ladder": [m["name"] for m in ladder], "calibration": calibration})

        def do_POST(self):  # noqa: N802
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            body = json.loads(raw or b"{}")
            dump = os.environ.get("ROUTER_DUMP_DIR")      # debugging: keep a few requests that carry tool results
            if dump and any(m.get("role") == "tool" for m in body.get("messages") or []):
                Path(dump).mkdir(parents=True, exist_ok=True)
                if len(list(Path(dump).iterdir())) < 6:
                    (Path(dump) / f"req{len(list(Path(dump).iterdir())) + 1}.json").write_bytes(raw)
            state = harness_state(cfg.get("harness", "http://127.0.0.1:8765"))
            d: Decision = decide(body, ladder, calibration, state, cfg)
            if state.get("unreachable"):
                d.reasons.append("harness unreachable")
            started, attempts = time.time(), []
            auth = self.headers.get("Authorization", "")
            while True:
                body["model"] = d.model_id
                req = urllib.request.Request(upstream + self.path, data=json.dumps(body).encode(), method="POST",
                                             headers={"Authorization": auth, "Content-Type": "application/json",
                                                      "User-Agent": "curl/8.7.1"})
                try:
                    resp = urllib.request.urlopen(req, timeout=900)
                    status = resp.status
                    break
                except urllib.error.HTTPError as e:
                    attempts.append(f"{d.model}: HTTP {e.code}")
                    if (e.code == 429 or e.code >= 500) and d.tier < len(ladder) - 1:
                        d.tier += 1
                        d.model, d.model_id = ladder[d.tier]["name"], ladder[d.tier]["id"]
                        d.reasons.append(f"provider error {e.code} → up one")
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
            route = f"{d.model} ({'; '.join(d.reasons)})".replace("→", "->").replace("≈", "~")
            self.send_header("x-harness-route", route.encode("ascii", "replace").decode()[:500])
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            tail = b""
            while chunk := resp.read1(65536):
                tail = (tail + chunk)[-20000:]
                self.wfile.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
                self.wfile.flush()
            text = tail.decode("utf-8", "ignore")
            try:
                rules_hdr = json.loads(resp.headers.get("x-tfy-applied-rules") or "{}")
            except ValueError:
                rules_hdr = {}
            served = (rules_hdr.get("routing_config") or {}) if isinstance(rules_hdr, dict) else {}
            num = lambda key: re.findall(rf'"{key}"\s*:\s*([0-9.eE+-]+)', text)  # noqa: E731
            write_log(log_path, {
                "at": datetime.now().isoformat(timespec="seconds"), **d.as_dict(), "status": status,
                "served_by": served.get("resolved_model"), "attempts": attempts,
                "prompt_tokens": int(float(num("prompt_tokens")[-1])) if num("prompt_tokens") else None,
                "completion_tokens": int(float(num("completion_tokens")[-1])) if num("completion_tokens") else None,
                "cost_usd": float(num("costInUSD")[-1]) if num("costInUSD") else None,
                "seconds": round(time.time() - started, 2), "case": state.get("case"), "run": state.get("run"),
            })
            self.wfile.write(b"0\r\n\r\n")              # after the log line: a finished reply means a logged decision

    return Router


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "config/router.yaml"))
    args = ap.parse_args()
    cfg, calibration = load(Path(args.config))
    log_path = ROOT / cfg.get("log", "runs/router/decisions.jsonl")
    port = int(cfg.get("port", 8780))
    print(f"harness router on http://127.0.0.1:{port} · ladder {[m['name'] for m in cfg['ladder']]} · "
          f"calibration {calibration.get('bands')} main {calibration.get('main')}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), make_handler(cfg, calibration, log_path)).serve_forever()


if __name__ == "__main__":
    main()
