"""Configure a fresh TrueForge for this project: the TrueFoundry gateway as a model provider (key from the
environment, never from the repo), then the MCP server and the agent (agent/register.py). Idempotent.

  TFY_API_KEY=... python -m agent.setup_trueforge [--mcp-url http://harness:8765/mcp]
"""

import argparse
import os
import sys

from agent.register import api
from agent.register import main as register

MODELS = {  # name in TrueForge -> gateway model id
    "deepseek-v4-1-flash": "tfy-managed/deepseek-v4.1-flash",
    "claude-haiku-5-5": "tfy-managed/claude-haiku-5-5",
    "claude-sonnet-5-5": "tfy-managed/claude-sonnet-5-5",
    "claude-opus-5-5": "tfy-managed/claude-opus-5-5",
    "glm-5-3-flash": "tfy-managed/glm-5.3-flash",
    "gpt-oss-120b": "tfy-managed/gpt-oss-120b",
    # TrueFoundry gateway virtual model (auto routing), set up for our team on 13 Dec: simple -> DeepSeek V4.1 Flash,
    # medium -> Haiku 5.5, hard -> Sonnet 5.5. It exists only on our tenant.
    "msme-review-router": "msme-review-router/msme-review-router",
}
# Auto model routing: TrueForge 0.189.0 standalone reports its own auto_model_routing as "not_supported", but the
# gateway's virtual model works as an ordinary model name: `make register MODEL=truefoundry/msme-review-router
# AGENT=msme-review-routed` (4 of 4 exact on 13 Dec). The judged agent stays on DeepSeek V4.1 Flash: the router sent
# every agent call to Sonnet (24 of 24 measured; it routes on the task, which is multi-step), about $0.3 a case.


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mcp-url", default=os.environ.get("MCP_URL", "http://127.0.0.1:8765/mcp"))
    args, rest = ap.parse_known_args()
    key = os.environ.get("TFY_API_KEY")
    if not key:
        sys.exit("Set TFY_API_KEY (a TrueFoundry key) in .env first.")
    # Keep models already configured (agents may use them: TrueForge refuses to remove a model in use), add ours.
    providers = api("GET", "/api/v1/settings/model-providers").get("data", [])
    existing = next((p["manifest"].get("models", []) for p in providers
                     if p.get("manifest", {}).get("name") == "truefoundry"), [])
    models = {m["name"]: m for m in existing}
    for name, mid in MODELS.items():
        models.setdefault(name, {"model_id": mid, "name": name,
                                 "properties": {"context_length": 128000, "max_output_tokens": 16384}})
    api("PUT", "/api/v1/settings/model-providers", {"manifest": {
        "type": "custom", "name": "truefoundry",
        "base_url": os.environ.get("TFY_GATEWAY_BASE_URL", "https://gateway.truefoundry.ai"),
        "auth": {"api_key": key}, "models": list(models.values())}})
    print(f"model provider truefoundry: {len(models)} models ({', '.join(MODELS)} included)")
    # Our own router (harness/router): TrueForge sees one model, harness/harness-router; the router picks the gateway
    # model per call from the harness's signals and our calibration, and forwards it with this same key.
    api("PUT", "/api/v1/settings/model-providers", {"manifest": {
        "type": "custom", "name": "harness",
        "base_url": os.environ.get("ROUTER_URL", "http://127.0.0.1:8780"),
        "auth": {"api_key": key},
        "models": [{"model_id": "harness-router", "name": "harness-router",
                    "properties": {"context_length": 1000000, "max_output_tokens": 16384}}]}})
    print("model provider harness: harness-router (start it with make router)")
    sys.argv = [sys.argv[0], "--mcp-url", args.mcp_url, *rest]
    register()


if __name__ == "__main__":
    main()
