"""Run the local Codex CLI and translate its JSONL events for the sidebar."""

import asyncio
import json
from pathlib import Path
import shutil
import tempfile
from typing import get_args

from app.config import AppConfig, CodexReasoningEffort
from app.engines.antigravity_cli_engine import AntigravityCLIEngine
from app.engines.base import AgentEvent, BaseEngine
from app.prompts import build_system_instructions, build_user_prompt


_APP_CLI = "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"


class CodexCLIEngine(BaseEngine):
    name = "codex_cli"

    def __init__(self, config: AppConfig):
        self.config = config
        self.processes = {}
        self.authenticated: bool | None = None
        self._models = None
        self._models_lock = asyncio.Lock()

    def executable(self):
        if self.config.codex_path is not None:
            return shutil.which(str(self.config.codex_path.expanduser().absolute()))
        return shutil.which("codex") or shutil.which(str(Path.home() / ".local/bin/codex")) or shutil.which(_APP_CLI)

    def status(self):
        executable = self.executable()
        if not executable:
            message = "找不到 Codex CLI，请安装或设置 codex_path"
        elif self.authenticated is None:
            message = "正在检查 Codex CLI 登录"
        elif not self.authenticated:
            message = "请先在终端运行 codex login"
        else:
            message = "就绪"
        return {
            "engine": self.name,
            "ready": bool(executable and self.authenticated and self.config.vault_path.is_dir()),
            "has_auth": self.authenticated,
            "message": message,
        }

    async def probe_auth(self):
        executable = self.executable()
        if not executable:
            return
        process = None
        try:
            process = await asyncio.create_subprocess_exec(
                executable, "login", "status", start_new_session=True,
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            self.authenticated = await asyncio.wait_for(process.wait(), 10) == 0
        except (OSError, TimeoutError):
            self.authenticated = False
        finally:
            if process is not None:
                await AntigravityCLIEngine.stop_process(process)

    async def model_catalog(self, refresh=False):
        async with self._models_lock:
            if self._models is None or refresh:
                try:
                    models = await self._query_models()
                except (OSError, TimeoutError, ValueError, EOFError):
                    pass
                else:
                    self._models = models

        entries = []
        default_model = self.config.codex_model
        supported = get_args(CodexReasoningEffort)
        for model in self._models or []:
            slug = model.get("model")
            if not slug or (model.get("hidden") and slug != default_model):
                continue
            efforts = [
                item["reasoningEffort"] for item in model.get("supportedReasoningEfforts", [])
                if item.get("reasoningEffort") in supported
            ]
            default_effort = model.get("defaultReasoningEffort")
            entries.append({
                "id": slug,
                "label": model.get("displayName") or slug,
                "efforts": efforts,
                "default_effort": default_effort if default_effort in efforts else None,
            })
            if default_model is None and model.get("isDefault"):
                default_model = slug
        return {"models": entries, "default_model": default_model}

    async def _query_models(self):
        executable = self.executable()
        if not executable:
            return []
        process = await asyncio.create_subprocess_exec(
            executable, "app-server", "--listen", "stdio://", start_new_session=True,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, limit=2 * 1024 * 1024,
        )

        async def send(method, params=None, request_id=None):
            payload = {"method": method}
            if params is not None:
                payload["params"] = params
            if request_id is not None:
                payload["id"] = request_id
            process.stdin.write(json.dumps(payload).encode() + b"\n")
            await process.stdin.drain()
            if request_id is None:
                return
            async for line in process.stdout:
                response = json.loads(line)
                if response.get("id") == request_id:
                    if "result" not in response:
                        raise ValueError(f"Codex app-server rejected {method}")
                    return response["result"]
            raise EOFError(f"Codex app-server closed before {method}")

        try:
            async with asyncio.timeout(12):
                await send("initialize", {
                    "clientInfo": {"name": "zotero_obsidian_agent", "title": "Zotero Obsidian Agent", "version": "0.2.5"},
                }, 0)
                await send("initialized")
                models = []
                cursor = None
                request_id = 1
                while True:
                    result = await send("model/list", {"cursor": cursor, "limit": 100}, request_id)
                    models.extend(result.get("data", []))
                    cursor = result.get("nextCursor")
                    if not cursor:
                        return models
                    request_id += 1
        finally:
            process.stdin.close()
            await AntigravityCLIEngine.stop_process(process)

    async def stream_chat(
        self, session_id, message, action=None, zotero_context=None, *,
        conversation_id=None, model=None, reasoning_effort=None, permission_mode=None,
    ):
        executable = self.executable()
        if not executable or not self.config.vault_path.is_dir():
            yield AgentEvent("error", "找不到 Codex CLI 或 Obsidian Vault")
            return

        workspace_write = (permission_mode or self.config.permission_mode) == "workspace_auto"
        if action in {"ingest_raw", "approve_ingest", "inspool"} and not workspace_write:
            yield AgentEvent("error", "请切换到 Codex CLI 的「Vault 可写」权限再执行此操作")
            return
        vault_path = self.config.vault_path.resolve()
        user_prompt = build_user_prompt(message, action, zotero_context)
        if not user_prompt:
            yield AgentEvent("error", "请输入问题或选择快捷操作")
            return
        prompt = build_system_instructions(vault_path) + "\n\n" + user_prompt
        if not workspace_write:
            prompt += "\n\n本轮为只读模式。若需要写入，请说明拟议改动。"

        args = [
            executable, "-a", "never", "exec", "--json", "--ignore-user-config",
            "--skip-git-repo-check", "-C", str(vault_path), "-s",
            "workspace-write" if workspace_write else "read-only",
        ]
        if workspace_write:
            args += ["-c", "sandbox_workspace_write.exclude_tmpdir_env_var=true",
                     "-c", "sandbox_workspace_write.exclude_slash_tmp=true"]
        if conversation_id:
            args += ["resume", conversation_id]
        if selected_model := model or self.config.codex_model:
            args += ["-m", selected_model]
        if reasoning_effort:
            args += ["-c", f"model_reasoning_effort={json.dumps(reasoning_effort)}"]
        args += ["-"]

        process = None
        completed = None
        failure = ""
        answer_sent = False
        with tempfile.TemporaryFile() as stderr:
            try:
                async with asyncio.timeout(self.config.cli_timeout_seconds):
                    process = await asyncio.create_subprocess_exec(
                        *args, cwd=vault_path, start_new_session=True,
                        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                        stderr=stderr, limit=8 * 1024 * 1024,
                    )
                    self.processes[session_id] = process
                    process.stdin.write(prompt.encode())
                    try:
                        await process.stdin.drain()
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                    process.stdin.close()

                    async for raw in process.stdout:
                        if not raw.strip():
                            continue
                        event = json.loads(raw)
                        kind = event.get("type")
                        item = event.get("item") or {}
                        if kind == "thread.started":
                            yield AgentEvent("meta", "connected", {
                                "engine": self.name, "session_id": session_id,
                                "cli_conversation_id": event["thread_id"],
                            })
                        elif kind == "item.completed" and item.get("type") == "agent_message" and item.get("text"):
                            yield AgentEvent("delta", ("\n\n" if answer_sent else "") + item["text"])
                            answer_sent = True
                        elif kind in {"item.started", "item.completed"} and item.get("type") == "command_execution":
                            if kind == "item.started":
                                yield AgentEvent("tool_call", "run_command", {
                                    "name": "run_command", "args": {"command": item.get("command")},
                                })
                            else:
                                yield AgentEvent("tool_result", "run_command", {
                                    "name": "run_command", "output": (item.get("aggregated_output") or "")[:4000],
                                    "error": item.get("exit_code") or None,
                                })
                        elif kind == "turn.completed":
                            completed = event
                        elif kind == "turn.failed":
                            failure = (event.get("error") or {}).get("message") or failure
                        elif kind == "error":
                            failure = event.get("message") or failure
                    code = await process.wait()

                if code or completed is None:
                    stderr.seek(max(0, stderr.tell() - 4096))
                    details = failure or stderr.read().decode(errors="replace").strip()
                    yield AgentEvent("error", details or f"Codex CLI 提前退出（{code}）")
                else:
                    self.authenticated = True
                    yield AgentEvent("done", "completed", {"usage": completed.get("usage")})
            except TimeoutError:
                yield AgentEvent("error", "Codex CLI 执行超时")
            except (OSError, ValueError, KeyError) as exc:
                yield AgentEvent("error", f"Codex CLI 执行失败：{exc}")
            finally:
                if process is not None:
                    await AntigravityCLIEngine.stop_process(process)
                    self.processes.pop(session_id, None)

    async def reset_session(self, session_id):
        if process := self.processes.get(session_id):
            await AntigravityCLIEngine.stop_process(process)

    async def close_all(self):
        await asyncio.gather(*(AntigravityCLIEngine.stop_process(p) for p in self.processes.values()))
