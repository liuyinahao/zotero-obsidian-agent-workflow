import asyncio
import json

from app.config import AppConfig
from app.engines.antigravity_cli_engine import AntigravityCLIEngine, parse_models_output


def test_stream_and_resume(tmp_path):
    cli = tmp_path / "agy"
    cli.write_text(
        "#!/bin/sh\n"
        "printf '%s\\n' \"$@\" > argv\n"
        "printf '%s\\n' "
        + " ".join("'" + json.dumps(event) + "'" for event in [
            {"event": "init", "conversation_id": "conversation-id"},
            {"event": "step_update", "step_update": {"step_index": 2, "state": "ACTIVE", "step_type": "tool", "tool_info": {"name": "view_file", "parameters": {"AbsolutePath": "/tmp/note"}}}},
            {"event": "step_update", "step_update": {"step_index": 2, "state": "DONE", "step_type": "tool", "tool_info": {"name": "view_file", "output": "test"}}},
            {"event": "step_update", "step_update": {"step_index": 3, "state": "ACTIVE", "step_type": "agent_response", "text_delta": "答"}},
            {"event": "result", "result": {"status": "SUCCESS", "response": "答"}},
        ])
        + "\n"
    )
    cli.chmod(0o700)
    engine = AntigravityCLIEngine(AppConfig(agy_path=cli, vault_path=tmp_path))

    async def run():
        return [event async for event in engine.stream_chat(
            "test", "hello", conversation_id="old-id", hook_token="token")]

    events = asyncio.run(run())
    assert [event.type for event in events] == ["meta", "tool_call", "tool_result", "delta", "done"]
    assert events[0].data["cli_conversation_id"] == "conversation-id"
    assert events[3].content == "答"
    assert "--conversation\nold-id\n" in (tmp_path / "argv").read_text()


def test_closing_stream_terminates_subprocess(tmp_path):
    cli = tmp_path / "agy"
    cli.write_text(
        "#!/bin/sh\n"
        "echo $$ > pid\n"
        "echo '{\"event\":\"init\",\"conversation_id\":\"id\"}'\n"
        "exec sleep 100\n"
    )
    cli.chmod(0o700)
    engine = AntigravityCLIEngine(AppConfig(agy_path=cli, vault_path=tmp_path))

    async def run():
        stream = engine.stream_chat("cancel", "hello", hook_token="token")
        assert (await anext(stream)).type == "meta"
        process = engine.processes["cancel"]
        await stream.aclose()
        assert process.returncode is not None
        assert engine.processes == {}

    asyncio.run(run())


def test_parse_models_output_groups_variants():
    raw = (
        "\r⠋ Fetching available models...\r⠙ Fetching available models...\r"
        "gemini-4-neon-high              Gemini 4 Neon (High)\n"
        "gemini-4-neon-low\tGemini 4 Neon (Low)\n"
        "gemini-4-neon-xhigh\tGemini 4 Neon (XHigh)\n"
        "gemini-pro-orchestrator-neon\tOrchestrator (Neon)\n"
    )
    parsed = parse_models_output(raw)
    assert parsed == [
        {
            "id": "gemini-4-neon",
            "label": "Gemini 4 Neon",
            "efforts": ["low", "high", "xhigh"],
            "variants": {
                "low": "gemini-4-neon-low",
                "high": "gemini-4-neon-high",
                "xhigh": "gemini-4-neon-xhigh",
            },
        },
        {
            "id": "gemini-pro-orchestrator-neon",
            "label": "Orchestrator (Neon)",
            "efforts": [],
            "variants": {},
        },
    ]


def test_resolve_model_effort_and_permission_env(tmp_path):
    cli = tmp_path / "agy"
    cli.write_text(
        "#!/bin/sh\n"
        "printf '%s\\n' \"$@\" > argv\n"
        "printf '%s\\n' \"$ZOA_PERMISSION_MODE\" > perm_env\n"
        "echo '{\"event\":\"result\",\"result\":{\"status\":\"SUCCESS\",\"response\":\"ok\"}}'\n"
    )
    cli.chmod(0o700)
    engine = AntigravityCLIEngine(AppConfig(agy_path=cli, vault_path=tmp_path))
    engine.models_cache = parse_models_output(
        "gemini-4-neon-medium   Gemini 4 Neon (Medium)\n"
        "gemini-4-neon-xhigh    Gemini 4 Neon (XHigh)\n"
        "gemini-pro-orchestrator-neon  Orchestrator (Neon)\n"
    )

    assert engine.resolve_model_and_effort("gemini-4-neon", "xhigh") == ("gemini-4-neon-xhigh", None)
    assert engine.resolve_model_and_effort("gemini-4-neon", None) == ("gemini-4-neon-medium", None)
    assert engine.resolve_model_and_effort("gemini-pro-orchestrator-neon", "high") == (
        "gemini-pro-orchestrator-neon",
        "high",
    )
    assert engine.resolve_model_and_effort(None, "high") == (None, "high")

    async def run():
        return [
            event
            async for event in engine.stream_chat(
                "s1",
                "hello",
                hook_token="tok",
                model="gemini-4-neon",
                reasoning_effort="xhigh",
                permission_mode="full_auto",
            )
        ]

    events = asyncio.run(run())
    assert events[-1].type == "done"
    argv_lines = (tmp_path / "argv").read_text().splitlines()
    assert "--model" in argv_lines
    assert argv_lines[argv_lines.index("--model") + 1] == "gemini-4-neon-xhigh"
    assert "--effort" not in argv_lines
    settings_json = json.loads(argv_lines[argv_lines.index("--settings") + 1])
    assert settings_json["toolPermission"] == "request-review"
    assert (tmp_path / "perm_env").read_text().strip() == "full_auto"
