"""Unit tests for TrueForge agent manifests (approval gates, deferred loading, read-only watcher)."""

from agent.register import CORE_PRELOAD_TOOLS, spec, watch_spec


def test_default_review_spec_gates_payment_by_name():
    m = spec("truefoundry/deepseek-v4-1-flash")
    mcp = m["mcp_servers"][0]
    assert mcp["require_approval_for_tools"] == ["release_payment_batch", "file_return"]
    assert m["config"]["generative_ui"]["enabled"] is True
    assert m["config"]["ask_user_questions"]["enabled"] is False   # holds, never asks
    assert m["config"]["dynamic_sub_agents"]["enabled"] is True
    assert m["config"]["sandbox"]["enabled"] is False


def test_deferred_spec_uses_selective_preloading():
    m = spec("truefoundry/deepseek-v4-1-flash", deferred=True)
    mcp = m["mcp_servers"][0]
    assert mcp["preload"] is False
    assert mcp["preload_tools"] == CORE_PRELOAD_TOOLS
    assert "expand" not in mcp["preload_tools"]
    assert "release_payment_batch" not in mcp["preload_tools"]


def test_skill_spec_enables_daytona_sandbox_and_attaches_skill():
    m = spec("truefoundry/deepseek-v4-1-flash", skill_url="https://github.com/VirusHacks/forge")
    assert m["config"]["sandbox"] == {"enabled": True, "environment_name": "trueforge-sandbox-env"}
    assert m["skills"] == [{"name": "msme-rulebook"}]


def test_watch_spec_is_strictly_read_only_and_unattended():
    m = watch_spec("truefoundry/deepseek-v4-1-flash")
    mcp = m["mcp_servers"][0]
    assert mcp["enable_tools"] == ["@read-only"]
    assert set(mcp["disable_tools"]) >= {"release_payment_batch", "file_return", "record_facts"}
    assert mcp["preload"] is False
    assert m["config"]["ask_user_questions"]["enabled"] is False


def test_main_thread_compacts_only_large_contexts():
    from agent.register import spec
    compaction = spec("truefoundry/deepseek-v4-1-flash")["config"]["context_management"]["compaction"]
    assert compaction["enabled"] and compaction["trigger"] == {"type": "input_tokens", "value": 80000}
