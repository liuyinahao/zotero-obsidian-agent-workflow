"""Antigravity Python SDK engine backed by local Obsidian Vault workspace."""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from google.antigravity import Agent, BuiltinTools, CapabilitiesConfig, LocalAgentConfig, types
from google.antigravity.hooks import policy

from app import vault
from app.approvals import ApprovalManager
from app.config import AppConfig
from app.engines.base import AgentEvent, BaseEngine
from app.prompts import ActionType, ZoteroContext, build_system_instructions, build_user_prompt


def _make_move_tool(vault_path: Path):
    def move_vault_entry(source_rel_path: str, dest_rel_path: str) -> dict[str, Any]:
        """Moves a file or folder inside the Obsidian Vault without overwriting.

        Use ONLY when archiving an approved pending_review ingest unit from
        raw/unprocessed/ to raw/processed/ after explicit user confirmation.
        Fails immediately if either path escapes the Vault or destination exists.

        Args:
            source_rel_path: Relative path inside the Vault to move from.
            dest_rel_path: Relative destination path inside the Vault.
        """
        return vault.move_vault_entry(vault_path, source_rel_path, dest_rel_path)

    return move_vault_entry


@dataclass
class _SessionHolder:
    agent: Agent
    config_key: tuple[str | None, str]
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class AntigravityEngine(BaseEngine):
    """Runs stateful local Agent sessions scoped to the Obsidian Vault."""

    name = "antigravity"

    def __init__(self, config: AppConfig, approvals: ApprovalManager | None = None) -> None:
        self._config = config
        self._approvals = approvals
        self._sessions: dict[str, _SessionHolder] = {}
        self._sessions_lock = asyncio.Lock()

    def status(self) -> dict[str, Any]:
        has_auth = self._config.has_antigravity_auth()
        return {
            "engine": self.name,
            "ready": has_auth and self._config.vault_path.is_dir(),
            "has_auth": has_auth,
            "model": self._config.antigravity_model or "default (gemini-4-hydrogen)",
            "message": (
                "就绪"
                if has_auth
                else "未检测到 GEMINI_API_KEY 或 Vertex AI 凭据，请在环境变量或 config.json 中配置。"
            ),
        }

    def _build_agent(
        self, session_id: str, model: str | None = None, permission_mode: str | None = None,
    ) -> Agent:
        vault_root = str(self._config.vault_path.resolve())
        read_tools = [
            BuiltinTools.LIST_DIR, BuiltinTools.SEARCH_DIR,
            BuiltinTools.FIND_FILE, BuiltinTools.VIEW_FILE,
        ]
        effective_perm = permission_mode or self._config.permission_mode
        allow_writes = effective_perm != "read_only" and self._approvals is not None

        async def approve(call: types.ToolCall) -> bool:
            result = await self._approvals.request(session_id, str(call.name), call.args, vault_root)
            return result["status"] == "approved"

        policies = [policy.allow(tool) for tool in [*read_tools, BuiltinTools.FINISH]]
        if allow_writes:
            policies.extend(policy.ask_user(tool, handler=approve) for tool in (
                BuiltinTools.CREATE_FILE, BuiltinTools.EDIT_FILE, "move_vault_entry",
            ))
        policies.append(policy.deny_all())
        cfg_kwargs: dict[str, Any] = {
            "system_instructions": build_system_instructions(self._config.vault_path),
            "workspaces": [vault_root],
            "capabilities": CapabilitiesConfig(
                enable_subagents=False,
                enabled_tools=read_tools + ([BuiltinTools.CREATE_FILE, BuiltinTools.EDIT_FILE] if allow_writes else []),
            ),
            "tools": [_make_move_tool(self._config.vault_path)] if allow_writes else [],
            "policies": policies,
            "conversation_id": hashlib.sha256(f"zoa-{session_id}".encode()).hexdigest(),
        }
        api_key = self._config.resolve_gemini_api_key()
        if api_key:
            cfg_kwargs["api_key"] = api_key
        effective_model = (model or self._config.antigravity_model or "").strip() or None
        if effective_model:
            cfg_kwargs["model"] = effective_model

        return Agent(LocalAgentConfig(**cfg_kwargs))

    async def _get_or_create_session(
        self, session_id: str, model: str | None = None, permission_mode: str | None = None,
    ) -> _SessionHolder:
        effective_model = (model or self._config.antigravity_model or "").strip() or None
        effective_perm = permission_mode or self._config.permission_mode
        desired_key = (effective_model, effective_perm)

        old_holder: _SessionHolder | None = None
        async with self._sessions_lock:
            holder = self._sessions.get(session_id)
            if holder is not None and holder.config_key == desired_key:
                return holder
            if holder is not None:
                old_holder = self._sessions.pop(session_id)

        if old_holder is not None:
            try:
                await old_holder.agent.__aexit__(None, None, None)
            except Exception:
                pass

        async with self._sessions_lock:
            holder = self._sessions.get(session_id)
            if holder is not None and holder.config_key == desired_key:
                return holder
            agent = self._build_agent(session_id, model=effective_model, permission_mode=effective_perm)
            await agent.__aenter__()
            holder = _SessionHolder(agent=agent, config_key=desired_key)
            self._sessions[session_id] = holder
            return holder

    async def _drop_session(self, session_id: str) -> None:
        async with self._sessions_lock:
            holder = self._sessions.pop(session_id, None)
        if holder is not None:
            try:
                await holder.agent.__aexit__(None, None, None)
            except Exception:
                pass

    async def stream_chat(
        self,
        session_id: str,
        message: str,
        action: ActionType | None = None,
        zotero_context: ZoteroContext | None = None,
        *,
        model: str | None = None,
        reasoning_effort: str | None = None,
        permission_mode: str | None = None,
    ) -> AsyncIterator[AgentEvent]:
        if not self._config.vault_path.is_dir():
            yield AgentEvent(
                type="error",
                content=f"Obsidian Vault 目录不存在: {self._config.vault_path}",
            )
            return

        if not self._config.has_antigravity_auth():
            yield AgentEvent(
                type="error",
                content=(
                    "Antigravity 引擎未配置认证凭据。请在项目根目录 config.json 设置 "
                    "`gemini_api_key`，或导出环境变量 `GEMINI_API_KEY`（或 Vertex AI 环境变量）后重启服务。"
                ),
            )
            return

        prompt = build_user_prompt(message=message, action=action, zotero_context=zotero_context)
        if not prompt.strip():
            yield AgentEvent(type="error", content="请输入问题或选择一个快捷工作流操作。")
            return

        effective_model = (model or self._config.antigravity_model or "").strip() or None
        effective_perm = permission_mode or self._config.permission_mode
        yield AgentEvent(
            type="meta",
            content="connected",
            data={
                "engine": self.name,
                "session_id": session_id,
                "model": effective_model,
                "reasoning_effort": reasoning_effort or self._config.reasoning_effort,
                "permission_mode": effective_perm,
            },
        )

        try:
            holder = await self._get_or_create_session(
                session_id, model=effective_model, permission_mode=effective_perm,
            )
        except Exception as exc:
            yield AgentEvent(
                type="error",
                content=f"启动 Antigravity Agent 会话失败: {exc}",
            )
            return

        async with holder.lock:
            try:
                response = await holder.agent.chat(prompt)
                async for chunk in response.chunks:
                    if isinstance(chunk, types.Thought):
                        if chunk.text:
                            yield AgentEvent(type="thought", content=chunk.text)
                    elif isinstance(chunk, types.ToolCall):
                        yield AgentEvent(
                            type="tool_call",
                            content=str(chunk.name),
                            data={
                                "id": chunk.id,
                                "name": str(chunk.name),
                                "args": chunk.args,
                            },
                        )
                    elif isinstance(chunk, types.ToolResult):
                        yield AgentEvent(
                            type="tool_result",
                            content=str(chunk.name),
                            data={
                                "id": chunk.id,
                                "name": str(chunk.name),
                                "error": chunk.error,
                            },
                        )
                    elif isinstance(chunk, types.Text):
                        if chunk.text:
                            yield AgentEvent(type="delta", content=chunk.text)

                yield AgentEvent(type="done", content="completed")
            except asyncio.CancelledError:
                await self._drop_session(session_id)
                raise
            except Exception as exc:
                await self._drop_session(session_id)
                yield AgentEvent(
                    type="error",
                    content=f"Antigravity 执行失败: {exc}",
                )

    async def reset_session(self, session_id: str) -> None:
        await self._drop_session(session_id)

    async def close_all(self) -> None:
        async with self._sessions_lock:
            items = list(self._sessions.items())
            self._sessions.clear()
        for _, holder in items:
            try:
                await holder.agent.__aexit__(None, None, None)
            except Exception:
                pass
