"""Unit tests for the self-starting `make testset` runner (harness/eval/run_testset.py)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from harness.eval import run_testset


def test_ensure_services_spawns_nothing_when_all_healthy_and_configured():
    def fake_get(url: str, timeout: float = 2.5):
        if url.endswith("/api/v1/agents"):
            return 200, {"data": [{"name": "msme-review"}, {"name": "msme-review-routed"}]}
        if url.endswith("/api/v1/settings/mcp-servers"):
            return 200, {"data": [{"name": "msme-harness"}]}
        return 200, {"ok": True}

    with (
        patch.object(run_testset, "http_get_json", side_effect=fake_get),
        patch.object(run_testset, "_spawn") as mock_spawn,
        patch.object(run_testset.subprocess, "run") as mock_run,
    ):
        started = run_testset.ensure_services(
            "http://127.0.0.1:8790", "http://127.0.0.1:8765", "http://127.0.0.1:8780", "msme-review",
        )
    assert started == []
    mock_spawn.assert_not_called()
    mock_run.assert_not_called()


def test_ensure_services_auto_starts_down_services_and_configures_missing_agent():
    state = {"tf": False, "mcp": False, "router": False}

    def fake_get(url: str, timeout: float = 2.5):
        if ":8790/api/v1/agents" in url:
            return (200, {"data": []}) if state["tf"] else (0, None)
        if ":8790/api/v1/settings/mcp-servers" in url:
            return (200, {"data": []}) if state["tf"] else (0, None)
        if ":8765/api/health" in url:
            return (200, {"ok": True}) if state["mcp"] else (0, None)
        if ":8780/health" in url:
            return (200, {"ok": True}) if state["router"] else (0, None)
        return 0, None

    def fake_spawn(cmd, env, log_path):
        proc = MagicMock()
        proc.pid = 12345
        proc.poll.return_value = None
        if "trueforge" in " ".join(cmd):
            state["tf"] = True
        elif "harness.mcp.server" in " ".join(cmd):
            state["mcp"] = True
        elif "harness.router.server" in " ".join(cmd):
            state["router"] = True
        return proc

    with (
        patch.object(run_testset, "http_get_json", side_effect=fake_get),
        patch.object(run_testset, "_spawn", side_effect=fake_spawn) as mock_spawn,
        patch.object(run_testset.subprocess, "run") as mock_run,
    ):
        started = run_testset.ensure_services(
            "http://127.0.0.1:8790", "http://127.0.0.1:8765", "http://127.0.0.1:8780", "msme-review-routed",
        )

    assert [name for name, _ in started] == ["TrueForge", "Harness MCP", "Finance Router"]
    assert mock_spawn.call_count == 3
    mock_run.assert_called_once()
    assert "agent.setup_trueforge" in mock_run.call_args[0][0]
