"""Direct Gemini API engine with path-restricted Obsidian Vault tools."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types

from app import vault
from app.approvals import ApprovalManager
from app.config import AppConfig
from app.engines.base import AgentEvent, BaseEngine
from app.prompts import ActionType, ZoteroContext, build_system_instructions, build_user_prompt

MAX_TOOL_ROUNDS = 12
WRITE_TOOLS = {"write_vault_file", "move_vault_entry"}


def _build_vault_toolset(vault_path: Path) -> tuple[list[Callable[..., Any]], dict[str, Callable[..., Any]]]:
    """Creates path-sandboxed Vault functions exposed to Gemini function calling."""

    def list_vault_dir(relative_path: str = "") -> list[dict[str, Any]]:
        """Lists files and folders at a relative path inside the Obsidian Vault.

        Args:
            relative_path: Path relative to the Vault root. Empty string lists the root.
        """
        return vault.list_vault_dir(vault_path, relative_path)

    def search_vault_files(query: str, folder: str = "", limit: int = 20) -> list[dict[str, Any]]:
        """Searches Markdown files in the Obsidian Vault by filename and line text.

        Args:
            query: Case-insensitive keyword to search for.
            folder: Optional subfolder relative to Vault root, e.g. 'wiki' or 'raw'.
            limit: Maximum number of matching files to return (up to 50).
        """
        return vault.search_vault_files(vault_path, query=query, folder=folder, limit=limit)

    def read_vault_file(relative_path: str, start_line: int = 1, max_lines: int = 200) -> dict[str, Any]:
        """Reads line range from a file inside the Obsidian Vault.

        Args:
            relative_path: File path relative to Vault root, e.g. 'AGENTS.md' or 'wiki/index.md'.
            start_line: 1-based line number to start reading from.
            max_lines: Maximum number of lines to read (up to 500).
        """
        return vault.read_vault_file(vault_path, relative_path, start_line=start_line, max_lines=max_lines)

    def write_vault_file(relative_path: str, content: str, overwrite: bool = False) -> dict[str, Any]:
        """Writes or updates a file inside the Obsidian Vault.

        Never rewrite正文 inside raw/ unless explicitly asked by the user;
        only write workflow metadata, wiki pages, article notes, indexes, or logs.

        Args:
            relative_path: File path relative to Vault root.
            content: Full UTF-8 text content to write.
            overwrite: Must be true to replace an existing file.
        """
        return vault.write_vault_file(vault_path, relative_path, content, overwrite=overwrite)

    def move_vault_entry(source_rel_path: str, dest_rel_path: str) -> dict[str, Any]:
        """Moves a file or folder inside the Obsidian Vault without overwriting.

        Use ONLY when archiving an approved pending_review ingest unit after explicit
        user confirmation. Never overwrite an existing destination path.

        Args:
            source_rel_path: Relative source path inside the Vault.
            dest_rel_path: Relative destination path inside the Vault.
        """
        return vault.move_vault_entry(vault_path, source_rel_path, dest_rel_path)

    funcs: list[Callable[..., Any]] = [
        list_vault_dir,
        search_vault_files,
        read_vault_file,
        write_vault_file,
        move_vault_entry,
    ]
    return funcs, {fn.__name__: fn for fn in funcs}


@dataclass
class _GeminiSession:
    contents: list[types.Content] = field(default_factory=list)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class GeminiEngine(BaseEngine):
    """Direct Gemini API engine using google-genai with explicit tool dispatch."""

    name = "gemini"

    def __init__(self, config: AppConfig, approvals: ApprovalManager | None = None) -> None:
        self._config = config
        self._approvals = approvals
        self._sessions: dict[str, _GeminiSession] = {}
        self._sessions_lock = asyncio.Lock()

    def status(self) -> dict[str, Any]:
        api_key = self._config.resolve_gemini_api_key()
        return {
            "engine": self.name,
            "ready": bool(api_key) and self._config.vault_path.is_dir(),
            "has_auth": bool(api_key),
            "model": self._config.gemini_model,
            "message": (
                "就绪"
                if api_key
                else f"未设置 {self._config.gemini_api_key_env}，请配置后使用直连 Gemini 模式。"
            ),
        }

    async def _get_session(self, session_id: str) -> _GeminiSession:
        async with self._sessions_lock:
            session = self._sessions.get(session_id)
            if session is None:
                session = _GeminiSession()
                self._sessions[session_id] = session
            return session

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

        api_key = self._config.resolve_gemini_api_key()
        if not api_key:
            yield AgentEvent(
                type="error",
                content=(
                    f"Gemini 引擎未配置 API Key。请设置环境变量 `{self._config.gemini_api_key_env}` "
                    "或在项目根目录 `config.json` 中填写 `gemini_api_key`。"
                ),
            )
            return

        prompt = build_user_prompt(message=message, action=action, zotero_context=zotero_context)
        if not prompt.strip():
            yield AgentEvent(type="error", content="请输入问题或选择一个快捷工作流操作。")
            return

        effective_model = (model or self._config.gemini_model or "").strip() or self._config.gemini_model
        effective_perm = permission_mode or self._config.permission_mode
        yield AgentEvent(
            type="meta",
            content="connected",
            data={
                "engine": self.name,
                "model": effective_model,
                "reasoning_effort": reasoning_effort or self._config.reasoning_effort,
                "permission_mode": effective_perm,
                "session_id": session_id,
            },
        )

        session = await self._get_session(session_id)
        tool_funcs, tool_map = _build_vault_toolset(self._config.vault_path)
        if effective_perm == "read_only" or self._approvals is None:
            tool_funcs = [fn for fn in tool_funcs if fn.__name__ not in WRITE_TOOLS]
            tool_map = {fn.__name__: fn for fn in tool_funcs}
        client = genai.Client(api_key=api_key)
        gen_config = types.GenerateContentConfig(
            system_instruction=build_system_instructions(self._config.vault_path),
            tools=tool_funcs,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )

        async with session.lock:
            session.contents.append(
                types.Content(role="user", parts=[types.Part(text=prompt)])
            )
            try:
                for _ in range(MAX_TOOL_ROUNDS):
                    function_calls: list[types.FunctionCall] = []
                    model_parts: list[types.Part] = []

                    stream = await client.aio.models.generate_content_stream(
                        model=effective_model,
                        contents=session.contents,
                        config=gen_config,
                    )
                    async for chunk in stream:
                        if not chunk.candidates:
                            continue
                        candidate = chunk.candidates[0]
                        if not candidate.content or not candidate.content.parts:
                            continue
                        for part in candidate.content.parts:
                            model_parts.append(part)
                            if part.function_call:
                                function_calls.append(part.function_call)
                            elif part.text:
                                if part.thought:
                                    yield AgentEvent(type="thought", content=part.text)
                                else:
                                    yield AgentEvent(type="delta", content=part.text)

                    if model_parts:
                        session.contents.append(types.Content(role="model", parts=model_parts))

                    if not function_calls:
                        yield AgentEvent(type="done", content="completed")
                        return

                    response_parts: list[types.Part] = []
                    for fc in function_calls:
                        fn_name = fc.name or ""
                        fn_args = dict(fc.args or {})
                        yield AgentEvent(
                            type="tool_call",
                            content=fn_name,
                            data={"name": fn_name, "args": fn_args},
                        )
                        target_fn = tool_map.get(fn_name)
                        if target_fn is None:
                            result_payload: dict[str, Any] = {"error": f"未知工具: {fn_name}"}
                            err_text = result_payload["error"]
                        else:
                            try:
                                if fn_name in WRITE_TOOLS:
                                    approval = await self._approvals.request(
                                        session_id, fn_name, fn_args, self._config.vault_path,
                                    )
                                    if approval["status"] != "approved":
                                        raise PermissionError(approval.get("reason") or "用户拒绝该操作")
                                result = await asyncio.to_thread(target_fn, **fn_args)
                                result_payload = {"result": result}
                                err_text = None
                            except Exception as exc:
                                result_payload = {"error": str(exc)}
                                err_text = str(exc)

                        yield AgentEvent(
                            type="tool_result",
                            content=fn_name,
                            data={"name": fn_name, "error": err_text},
                        )
                        response_parts.append(
                            types.Part.from_function_response(
                                name=fn_name,
                                response=result_payload,
                            )
                        )

                    session.contents.append(types.Content(role="user", parts=response_parts))

                yield AgentEvent(
                    type="error",
                    content=f"工具调用轮数达到上限（{MAX_TOOL_ROUNDS} 轮），请缩小问题范围后重试。",
                )
            except Exception as exc:
                yield AgentEvent(type="error", content=f"Gemini API 请求失败: {exc}")

    async def reset_session(self, session_id: str) -> None:
        async with self._sessions_lock:
            self._sessions.pop(session_id, None)

    async def close_all(self) -> None:
        async with self._sessions_lock:
            self._sessions.clear()
