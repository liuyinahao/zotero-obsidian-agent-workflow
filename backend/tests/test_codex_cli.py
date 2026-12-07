import json

from fastapi.testclient import TestClient

from app.config import AppConfig
from app.main import create_app


def test_codex_stream_persists_and_resumes_native_thread(tmp_path):
    cli = tmp_path / "codex"
    thread = "00000000-0000-0000-0000-000000000123"
    cli.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = login ]; then exit 0; fi\n'
        "printf '%s\\n' \"$@\" > argv\n"
        "cat > prompt\n"
        "printf '%s\\n' "
        + " ".join("'" + json.dumps(event) + "'" for event in [
            {"type": "thread.started", "thread_id": thread},
            {"type": "item.completed", "item": {"type": "agent_message", "text": "已读取"}},
            {"type": "turn.completed", "usage": {"input_tokens": 10}},
        ])
        + "\n"
    )
    cli.chmod(0o700)
    config = AppConfig(codex_path=cli, vault_path=tmp_path, sessions_path=tmp_path / "sessions.sqlite")
    with TestClient(create_app(config), base_url="http://127.0.0.1") as client:
        assert "codex_cli" in client.get("/health").json()["engines"]
        request = {
            "session_id": "zotero-test",
            "engine": "codex_cli",
            "message": "请查询",
            "action": "query_wiki",
            "zotero_context": {"title": "测试文献"},
        }
        result = client.post("/chat/stream", json=request)
        assert result.status_code == 200
        assert "已读取" in result.text
        assert "query-wiki" in (tmp_path / "prompt").read_text()
        assert "测试文献" in (tmp_path / "prompt").read_text()
        assert "read-only" in (tmp_path / "argv").read_text().splitlines()
        history = client.get("/sessions/zotero-test").json()
        assert history["cli_conversation_id"] == thread
        assert history["messages"][-1]["content"] == "已读取"
        result = client.post("/chat/stream", json={
            **request, "permission_mode": "workspace_auto",
            "model": "test-model", "reasoning_effort": "ultra",
        })
        assert result.status_code == 200
        assert "resume\n" + thread in (tmp_path / "argv").read_text()
        assert "workspace-write" in (tmp_path / "argv").read_text().splitlines()
        assert '-m\ntest-model\n' in (tmp_path / "argv").read_text()
        assert 'model_reasoning_effort="ultra"' in (tmp_path / "argv").read_text().splitlines()


def test_codex_model_list_uses_cli_catalog_and_per_model_efforts(tmp_path):
    cli = tmp_path / "codex"
    cli.write_text('''#!/usr/bin/env python3
import json
import sys

if sys.argv[1:] == ["login", "status"]:
    sys.exit(0)
assert sys.argv[1] == "app-server"
request = json.loads(input())
assert request["method"] == "initialize"
print(json.dumps({"id": request["id"], "result": {}}), flush=True)
assert json.loads(input())["method"] == "initialized"
request = json.loads(input())
assert request["method"] == "model/list"
print(json.dumps({"id": request["id"], "result": {"data": [
    {"model": "test-model", "displayName": "Test model", "isDefault": True,
     "defaultReasoningEffort": "low",
     "supportedReasoningEfforts": [{"reasoningEffort": "low"}, {"reasoningEffort": "ultra"}]},
    {"model": "hidden-model", "hidden": True},
], "nextCursor": None}}), flush=True)
''')
    cli.chmod(0o700)
    config = AppConfig(codex_path=cli, vault_path=tmp_path, sessions_path=tmp_path / "sessions.sqlite")
    with TestClient(create_app(config), base_url="http://127.0.0.1") as client:
        result = client.get("/models", params={"engine": "codex_cli"}).json()["engines"]["codex_cli"]
        assert result["default_model"] == "test-model"
        assert result["models"] == [{
            "id": "test-model", "label": "Test model", "efforts": ["low", "ultra"],
            "default_effort": "low",
        }]
