"""Tests for FastAPI endpoints and SSE streaming format."""

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.config import AppConfig
from app.engines.base import AgentEvent, BaseEngine
from app.main import create_app
from app.prompts import ActionType, ZoteroContext


class FakeEngine(BaseEngine):
    """Deterministic fake engine used to test SSE streaming and session lifecycle."""

    def __init__(self, name: str = "antigravity") -> None:
        self.name = name
        self.reset_calls: list[str] = []
        self.last_prompt_args: dict[str, Any] = {}

    def status(self) -> dict[str, Any]:
        return {"engine": self.name, "ready": True, "has_auth": True, "message": "就绪"}

    async def stream_chat(
        self,
        session_id: str,
        message: str,
        action: ActionType | None = None,
        zotero_context: ZoteroContext | None = None,
    ) -> AsyncIterator[AgentEvent]:
        self.last_prompt_args = {
            "session_id": session_id,
            "message": message,
            "action": action,
            "zotero_context": zotero_context.model_dump() if zotero_context else None,
        }
        yield AgentEvent(type="meta", content="connected", data={"engine": self.name})
        yield AgentEvent(type="thought", content="先查看 wiki/index.md")
        yield AgentEvent(
            type="tool_call",
            content="view_file",
            data={"name": "view_file", "args": {"path": "wiki/index.md"}},
        )
        yield AgentEvent(type="delta", content="你好，")
        yield AgentEvent(type="delta", content="已检索 Vault。")
        yield AgentEvent(type="done", content="completed")

    async def reset_session(self, session_id: str) -> None:
        self.reset_calls.append(session_id)

    async def close_all(self) -> None:
        return None


def _setup_test_app(tmp_path: Path):
    vault = tmp_path / "Vault"
    (vault / ".agents" / "skills" / "ingest-raw").mkdir(parents=True)
    (vault / "raw" / "unprocessed").mkdir(parents=True)
    (vault / "raw" / "processed").mkdir(parents=True)
    (vault / "AGENTS.md").write_text("# AGENTS\n", encoding="utf-8")
    (vault / ".agents" / "skills" / "ingest-raw" / "SKILL.md").write_text(
        "---\nname: ingest-raw\ndescription: 处理 raw\n---\n",
        encoding="utf-8",
    )
    (vault / "raw" / "unprocessed" / "clip1.md").write_text("# Clip 1\n", encoding="utf-8")

    fake_ag = FakeEngine("antigravity")
    fake_gem = FakeEngine("gemini")
    cfg = AppConfig(vault_path=vault, default_engine="antigravity", sessions_path=tmp_path / "history.sqlite")
    app = create_app(config=cfg, engines={"antigravity": fake_ag, "gemini": fake_gem})
    return app, fake_ag, fake_gem


def test_health_vault_status_and_sessions(tmp_path: Path) -> None:
    app, fake_ag, fake_gem = _setup_test_app(tmp_path)
    with TestClient(app) as client:
        health_resp = client.get("/health")
        assert health_resp.status_code == 200
        health_data = health_resp.json()
        assert health_data["status"] == "ok"
        assert health_data["vault"]["ready"] is True
        assert health_data["engines"]["antigravity"]["ready"] is True

        status_resp = client.get("/vault/status")
        assert status_resp.status_code == 200
        status_data = status_resp.json()
        assert status_data["queue"]["counts"]["unprocessed"] == 1
        assert status_data["skills"][0]["name"] == "ingest-raw"

        session_resp = client.post("/sessions")
        assert session_resp.status_code == 200
        sid = session_resp.json()["session_id"]

        del_resp = client.delete(f"/sessions/{sid}")
        assert del_resp.status_code == 200
        assert sid in fake_ag.reset_calls
        assert sid in fake_gem.reset_calls


def test_chat_stream_sse_events(tmp_path: Path) -> None:
    app, fake_ag, _ = _setup_test_app(tmp_path)
    with TestClient(app) as client:
        resp = client.post(
            "/chat/stream",
            json={
                "session_id": "test-sess",
                "engine": "antigravity",
                "action": "query_wiki",
                "message": "MLKL 如何被激活？",
                "zotero_context": {
                    "item_key": "ABCD1234",
                    "title": "MLKL Paper",
                    "creators": ["Alice"],
                },
            },
        )
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]

        events = []
        for line in resp.text.splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line[len("data: "):]))

        assert [e["type"] for e in events] == [
            "meta",
            "thought",
            "tool_call",
            "delta",
            "delta",
            "done",
        ]
        assert fake_ag.last_prompt_args["action"] == "query_wiki"
        assert fake_ag.last_prompt_args["zotero_context"]["title"] == "MLKL Paper"


def test_history_survives_app_restart_and_rejects_web_origins(tmp_path: Path) -> None:
    app, _, _ = _setup_test_app(tmp_path)
    with TestClient(app) as client:
        assert client.get("/sessions", headers={"Origin": "https://example.net"}).status_code == 403
        assert client.get("/sessions", headers={"Origin": "null"}).status_code == 403
        payload = {"session_id": "history", "message": "问题", "zotero_context": {
            "title": "文献", "item_key": "ITEMKEY",
        }}
        assert client.post("/chat/stream", json=payload).status_code == 200

    restarted = create_app(app.state.runtime.config, app.state.runtime.engines)
    with TestClient(restarted) as client:
        assert [row["id"] for row in client.get("/sessions?item_key=ITEMKEY").json()] == ["history"]
        detail = client.get("/sessions/history").json()
        assert detail["messages"][0]["zotero_context"]["title"] == "文献"
        assert detail["messages"][1]["content"] == "你好，已检索 Vault。"
        assert client.patch("/sessions/history", json={"title": "恢复"}).json()["title"] == "恢复"
        assert client.delete("/sessions/history").status_code == 200
        assert client.get("/sessions/history").status_code == 404
        assert client.get("/sessions").json() == []


def test_models_endpoint_and_chat_params(tmp_path: Path) -> None:
    app, _, _ = _setup_test_app(tmp_path)
    with TestClient(app) as client:
        models_resp = client.get("/models")
        assert models_resp.status_code == 200
        models_data = models_resp.json()
        assert models_data["default_engine"] == "antigravity"
        assert models_data["default_permission_mode"] == "review"
        assert "gemini-2.5-pro" in [m["id"] for m in models_data["engines"]["gemini"]["models"]]

        chat_resp = client.post(
            "/chat/stream",
            json={
                "session_id": "param-sess",
                "engine": "antigravity",
                "model": "gemini-4-neon",
                "reasoning_effort": "high",
                "permission_mode": "workspace_auto",
                "message": "测试参数传递",
            },
        )
        assert chat_resp.status_code == 200
        assert '"type": "done"' in chat_resp.text
