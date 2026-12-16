"""Configure a fresh TrueForge for this project:
1. TrueFoundry gateway provider (`truefoundry`) — DeepSeek, GLM, Claude Haiku/Sonnet/Opus, gpt-oss.
2. Google Gemini native provider (`google-gemini`, optional when GEMINI_API_KEYS/GEMINI_API_KEY is set) — Vision OCR.
3. Finance-aware model router (`harness/harness-router`) — SA 320 materiality + risk-class + vision routing.
4. MCP server (`msme-harness` with Bearer auth), primary agent (`msme-review`), finance-routed agent
   (`msme-review-routed`), Vision OCR agent (`msme-ocr`), and read-only scheduled watcher (`msme-due-watch`).

Idempotent. Run:  TFY_API_KEY=... python -m agent.setup_trueforge [--mcp-url http://harness:8765/mcp]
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
    "msme-review-router": "msme-review-router/msme-review-router",
}


def _first_gemini_key() -> str:
    raw = os.environ.get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEYS") or ""
    for part in raw.split(","):
        if part.strip():
            return part.strip()
    return ""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mcp-url", default=os.environ.get("MCP_URL", "http://127.0.0.1:8765/mcp"))
    args, rest = ap.parse_known_args()
    key = os.environ.get("TFY_API_KEY")
    if not key:
        sys.exit("Set TFY_API_KEY (a TrueFoundry key) in .env first.")

    # 1. TrueFoundry gateway provider (keep any models already configured so active agents aren't broken).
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

    # 2. Optional native Google Gemini provider inside TrueForge (used by msme-ocr for fast native Vision OCR).
    gemini_key = _first_gemini_key()
    ocr_model = os.environ.get("HARNESS_OCR_MODEL")
    existing_gemini = next((p["manifest"].get("models", []) for p in providers
                            if p.get("manifest", {}).get("type") == "google-gemini"), None)
    if existing_gemini:
        names = [m["name"] for m in existing_gemini]
        preferred = next((c for c in ("gemini-3-5-flash", "gemini-flash-latest", "gemini-2-5-flash")
                          if c in names), names[0])
        print(f"model provider google-gemini: already configured ({len(names)} models; msme-ocr -> {preferred})")
        ocr_model = ocr_model or f"google-gemini/{preferred}"
    elif gemini_key:
        try:
            api("PUT", "/api/v1/settings/model-providers", {"manifest": {
                "type": "google-gemini",
                "auth": {"api_key": gemini_key},
                "models": [
                    {"model_id": "gemini-3.5-flash", "name": "gemini-3-5-flash",
                     "properties": {"context_length": 1048576, "max_output_tokens": 65536}},
                    {"model_id": "gemini-flash-latest", "name": "gemini-flash-latest",
                     "properties": {"context_length": 1048576, "max_output_tokens": 65536}},
                ]}})
            print("model provider google-gemini: configured (gemini-3-5-flash available for msme-ocr)")
            ocr_model = ocr_model or "google-gemini/gemini-3-5-flash"
        except Exception as e:  # noqa: BLE001 - fall back cleanly to TrueFoundry Claude Haiku vision
            print(f"model provider google-gemini skipped ({e}); msme-ocr will use truefoundry/claude-haiku-5-5")
    ocr_model = ocr_model or "truefoundry/claude-haiku-5-5"

    # 3. Finance-aware model router (harness/router): TrueForge sees harness/harness-router;
    #    the router selects per call from SA 320 materiality, risk class, vision modality, and tool refusals.
    api("PUT", "/api/v1/settings/model-providers", {"manifest": {
        "type": "custom", "name": "harness",
        "base_url": os.environ.get("ROUTER_URL", "http://127.0.0.1:8780"),
        "auth": {"api_key": key},
        "models": [{"model_id": "harness-router", "name": "harness-router",
                    "properties": {"context_length": 200000, "max_output_tokens": 16384}}]}})
    print("model provider harness: harness-router (start it with make router)")

    # 3.5 Optional Daytona sandbox provider (enables Git-backed msme-rulebook skill & msme-review-skills).
    daytona_key = os.environ.get("DAYTONA_API_KEY", "").strip()
    if daytona_key:
        try:
            api("PUT", "/api/v1/settings/sandbox-providers", {"manifest": {
                "type": "daytona",
                "auth": {"api_key": daytona_key},
                "exec_timeout_ms": 120000,
                "auto_stop_interval_in_minutes": 15,
                "auto_archive_interval_in_minutes": 60,
                "auto_delete_interval_in_minutes": 1440,
            }})
            print("sandbox provider daytona: configured (msme-review-skills enabled)")
        except Exception as e:  # noqa: BLE001 - optional sandbox provider
            print(f"sandbox provider daytona skipped ({e})")

    # 4. Register MCP connector, Git-backed rulebook skill, and all 5 agents.
    extra = list(rest)
    if "--ocr-model" not in extra:
        extra += ["--ocr-model", ocr_model]
    if "--with-routed" not in extra:
        extra.append("--with-routed")
    if "--with-skills" not in extra:
        extra.append("--with-skills")
    if "--with-ocr" not in extra:
        extra.append("--with-ocr")
    sys.argv = [sys.argv[0], "--mcp-url", args.mcp_url, *extra]
    register()


if __name__ == "__main__":
    main()
