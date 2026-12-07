"""Run Antigravity's account-backed CLI using its native NDJSON protocol."""

from __future__ import annotations

import asyncio
import json
import os
import re
import shlex
import shutil
import signal
import sys
import tempfile
from pathlib import Path
from typing import Any

from app.config import AppConfig, PROJECT_ROOT
from app.engines.base import AgentEvent, BaseEngine
from app.prompts import build_system_instructions, build_user_prompt

HOOK_NAME = "zotero-obsidian-agent-approval"
HOOK_FILE = Path.home() / ".gemini" / "config" / "hooks.json"
HOOK_SCRIPT = PROJECT_ROOT / "scripts" / "agy_approval_hook.py"
CLI_SETTINGS = {
    "agentMode": "",
    "toolPermission": "request-review",
    "modelProvider": "",
    "allowNonWorkspaceAccess": False,
    "useG1Credits": False,
}
EFFORT_ORDER = ("low", "medium", "high", "xhigh", "max")
_MODEL_LINE_RE = re.compile(r"^([A-Za-z0-9._:-]+)(?:\t+|\s{2,})(.+?)\s*$")
_VARIANT_ID_RE = re.compile(r"^(.*)-(low|medium|high|xhigh|max)$")
_VARIANT_LABEL_RE = re.compile(r"\s*\((?:low|medium|high|xhigh|max)\)\s*$", re.IGNORECASE)


def parse_models_output(raw_text: str) -> list[dict[str, Any]]:
    """Parses `agy models` stdout into grouped model families with effort variants."""
    entries: list[dict[str, Any]] = []
    groups: dict[str, dict[str, Any]] = {}

    for raw_line in raw_text.splitlines():
        line = raw_line.split("\r")[-1].strip()
        if not line:
            continue
        match = _MODEL_LINE_RE.match(line)
        if not match:
            continue
        model_id, display_name = match.group(1), match.group(2).strip()
        variant_match = _VARIANT_ID_RE.match(model_id)
        if not variant_match:
            if model_id not in groups:
                item = {"id": model_id, "label": display_name, "efforts": [], "variants": {}}
                groups[model_id] = item
                entries.append(item)
            continue

        base_id, effort = variant_match.group(1), variant_match.group(2)
        base_label = _VARIANT_LABEL_RE.sub("", display_name).strip() or display_name
        group = groups.get(base_id)
        if group is None:
            group = {"id": base_id, "label": base_label, "efforts": [], "variants": {}}
            groups[base_id] = group
            entries.append(group)
        group["variants"][effort] = model_id

    for entry in entries:
        variants = entry["variants"]
        if variants:
            entry["efforts"] = [eff for eff in EFFORT_ORDER if eff in variants]
    return entries


def hook_definition():
    command = shlex.join([sys.executable, str(HOOK_SCRIPT)])
    return {"PreToolUse": [{"matcher": "*", "hooks": [{"command": command, "timeout": 325}]}]}


def hook_configured():
    try:
        return json.loads(HOOK_FILE.read_text()).get(HOOK_NAME) == hook_definition()
    except (OSError, ValueError, AttributeError):
        return False


class AntigravityCLIEngine(BaseEngine):
    name = "antigravity_cli"

    def __init__(self, config: AppConfig):
        self.config = config
        self.processes = {}
        self.authenticated = None
        self.auth_probe = None
        self.models_cache: list[dict[str, Any]] | None = None
        self._models_lock = asyncio.Lock()

    def executable(self):
        if self.config.agy_path is not None:
            return shutil.which(str(self.config.agy_path.expanduser()))
        return shutil.which("agy") or shutil.which(str(Path.home() / ".local/bin/agy"))

    def status(self):
        executable = self.executable()
        hooked = hook_configured()
        if not executable:
            message = "找不到 agy，请安装或设置 agy_path"
        elif not hooked:
            message = "审批 Hook 尚未配置"
        elif self.authenticated is None:
            message = "正在验证 Antigravity 登录"
        elif not self.authenticated:
            message = "Antigravity 登录或连线验证失败"
        else:
            message = "就绪"
        return {
            "engine": self.name, "ready": bool(executable and hooked and self.authenticated
                                               and self.config.vault_path.is_dir()),
            "has_auth": self.authenticated, "executable": executable,
            "approval_hook": hooked, "message": message,
        }

    async def list_models(self, refresh: bool = False) -> list[dict[str, Any]]:
        """Fetches and caches available Antigravity CLI models grouped by family."""
        if not refresh and self.models_cache is not None:
            return [dict(item) for item in self.models_cache]
        async with self._models_lock:
            if not refresh and self.models_cache is not None:
                return [dict(item) for item in self.models_cache]
            executable = self.executable()
            if not executable:
                return [dict(item) for item in (self.models_cache or [])]
            process = None
            try:
                process = await asyncio.create_subprocess_exec(
                    executable, "models", env=self.oauth_environment(),
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                    stdin=asyncio.subprocess.DEVNULL, start_new_session=True,
                )
                async with asyncio.timeout(15):
                    stdout, _ = await process.communicate()
                if process.returncode == 0:
                    parsed = parse_models_output(stdout.decode("utf-8", errors="replace"))
                    if parsed:
                        self.models_cache = parsed
            except (OSError, TimeoutError):
                pass
            finally:
                if process is not None:
                    await self.stop_process(process)
            return [dict(item) for item in (self.models_cache or [])]

    def resolve_model_and_effort(
        self, model: str | None, effort: str | None,
    ) -> tuple[str | None, str | None]:
        """Resolves a family ID + effort into CLI --model / --effort flags."""
        mod = (model if model is not None else self.config.antigravity_model) or None
        if isinstance(mod, str):
            mod = mod.strip() or None
        eff = (effort if effort is not None else self.config.reasoning_effort) or None
        if isinstance(eff, str):
            eff = eff.strip() or None

        if not mod:
            return None, eff

        for group in self.models_cache or []:
            if group["id"] != mod:
                continue
            variants = group.get("variants") or {}
            if not variants:
                return mod, eff
            if eff and eff in variants:
                return variants[eff], None
            if not eff:
                variant = variants.get("medium") or next(iter(variants.values()))
                return variant, None
            return mod, eff

        if _VARIANT_ID_RE.match(mod):
            return mod, None
        return mod, eff

    def argv(
        self, executable, prompt, conversation_id=None, *,
        model=None, reasoning_effort=None, permission_mode=None,
    ):
        settings = dict(CLI_SETTINGS)

        args = [
            executable, "--settings", json.dumps(settings), "--sandbox", "--disable-slash-commands",
            "-p", prompt, "--output-format", "stream-json",
        ]
        if conversation_id:
            args += ["--conversation", conversation_id]
        resolved_model, resolved_effort = self.resolve_model_and_effort(model, reasoning_effort)
        if resolved_model:
            args += ["--model", resolved_model]
        if resolved_effort:
            args += ["--effort", resolved_effort]
        return args

    @staticmethod
    def oauth_environment():
        return {key: value for key, value in os.environ.items() if key != "AGY_ADC_AUTH"}

    async def probe_auth(self):
        executable = self.executable()
        if not executable or not hook_configured():
            return
        self.auth_probe = asyncio.current_task()
        process = None
        try:
            with tempfile.TemporaryDirectory(prefix="zoa-agy-auth-") as cwd:
                args = self.argv(executable, "Reply with just OK.")
                args[3:3] = ["--mode", "plan"]
                process = await asyncio.create_subprocess_exec(
                    *args, cwd=cwd, env=self.oauth_environment(), stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL, stdin=asyncio.subprocess.DEVNULL,
                    start_new_session=True,
                )
                async with asyncio.timeout(30):
                    stdout, _ = await process.communicate()
                self.authenticated = process.returncode == 0 and any(
                    json.loads(line).get("result", {}).get("status") == "SUCCESS"
                    for line in stdout.splitlines() if line.lstrip().startswith(b"{")
                )
        except (OSError, TimeoutError, ValueError):
            self.authenticated = False
        finally:
            if process:
                await self.stop_process(process)
            self.auth_probe = None

    async def stream_chat(self, session_id, message, action=None, zotero_context=None,
                          *, conversation_id=None, hook_token=None,
                          model=None, reasoning_effort=None, permission_mode=None):
        executable = self.executable()
        if not executable or not hook_token or not self.config.vault_path.is_dir():
            yield AgentEvent("error", "找不到 agy、Vault 或有效的审批会话")
            return
        user_prompt = build_user_prompt(message, action, zotero_context)
        if not user_prompt:
            yield AgentEvent("error", "请输入问题或选择快捷操作")
            return
        prompt = (
            build_system_instructions(self.config.vault_path)
            + "\n查看、列出和搜索文件时使用内置文件工具。终端命令和写入由 Zotero 侧边栏单独审批。"
            + "\n\n" + user_prompt
        )
        effective_perm = permission_mode or self.config.permission_mode
        env = {
            **self.oauth_environment(),
            "ZOA_SESSION_ID": session_id, "ZOA_HOOK_TOKEN": hook_token,
            "ZOA_BRIDGE_URL": f"http://127.0.0.1:{self.config.port}",
            "ZOA_PERMISSION_MODE": effective_perm,
        }
        process = None
        stderr_file = tempfile.TemporaryFile()
        answer_sent = False
        tool_steps = set()
        result = None
        try:
            async with asyncio.timeout(self.config.cli_timeout_seconds):
                process = await asyncio.create_subprocess_exec(
                    *self.argv(
                        executable, prompt, conversation_id,
                        model=model, reasoning_effort=reasoning_effort, permission_mode=effective_perm,
                    ),
                    cwd=self.config.vault_path, env=env, stdin=asyncio.subprocess.DEVNULL,
                    stdout=asyncio.subprocess.PIPE, stderr=stderr_file,
                    start_new_session=True, limit=8 * 1024 * 1024,
                )
                self.processes[session_id] = process
                async for raw in process.stdout:
                    if not raw.strip():
                        continue
                    event = json.loads(raw)
                    event_type = event.get("event")
                    if event_type == "init":
                        yield AgentEvent("meta", "connected", {
                            "engine": self.name, "session_id": session_id,
                            "cli_conversation_id": event.get("conversation_id"),
                            "model": model or self.config.antigravity_model,
                            "reasoning_effort": reasoning_effort or self.config.reasoning_effort,
                            "permission_mode": effective_perm,
                        })
                    elif event_type == "step_update":
                        for step in self.map_step(event["step_update"], tool_steps):
                            answer_sent |= step.type == "delta"
                            yield step
                    elif event_type == "result":
                        result = event["result"]
                code = await process.wait()
                stderr_file.seek(max(0, stderr_file.tell() - 4096))
                diagnostics = stderr_file.read().decode(errors="replace").strip()

            if code or not result or result.get("status") != "SUCCESS":
                if "authentication required" in diagnostics.lower():
                    self.authenticated = False
                yield AgentEvent("error", (result or {}).get("error") or diagnostics
                                 or f"agy 提前退出（{code}）")
            else:
                self.authenticated = True
                if not answer_sent and result.get("response"):
                    yield AgentEvent("delta", result["response"])
                yield AgentEvent("done", "completed", {
                    "usage": result.get("usage"), "cli_conversation_id": result.get("conversation_id"),
                    "denied_actions": result.get("denied_actions"),
                })
        except TimeoutError:
            yield AgentEvent("error", "Antigravity CLI 执行超时")
        except (OSError, ValueError, KeyError) as exc:
            yield AgentEvent("error", f"Antigravity CLI 流读取失败：{exc}")
        finally:
            stderr_file.close()
            if process is not None:
                await self.stop_process(process)
                self.processes.pop(session_id, None)

    @staticmethod
    def map_step(step, tool_steps):
        step_type = step.get("step_type")
        text = step.get("text_delta")
        if text and step_type == "agent_response":
            yield AgentEvent("delta", text)
        elif text and step_type in {"thought", "thinking", "model_thought", "agent_thought"}:
            yield AgentEvent("thought", text)

        tool = step.get("tool_info") or {}
        name = tool.get("name") or step.get("tool_name")
        if not name:
            return
        index = step.get("step_index")
        if index not in tool_steps:
            tool_steps.add(index)
            yield AgentEvent("tool_call", name, {"name": name, "args": tool.get("parameters", {})})
        if step.get("state") in {"DONE", "ERROR", "CANCELLED", "CANCELED"}:
            error = tool.get("error")
            yield AgentEvent("tool_result", name, {
                "name": name, "output": tool.get("output"),
                "error": error.get("message") if isinstance(error, dict) else error,
            })

    @staticmethod
    async def stop_process(process):
        if process.returncode is not None:
            return
        try:
            os.killpg(process.pid, signal.SIGTERM)
            await asyncio.wait_for(process.wait(), 2)
        except ProcessLookupError:
            await process.wait()
        except TimeoutError:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            await process.wait()

    async def reset_session(self, session_id):
        if process := self.processes.get(session_id):
            await self.stop_process(process)

    async def close_all(self):
        if self.auth_probe is not None:
            self.auth_probe.cancel()
            await asyncio.gather(self.auth_probe, return_exceptions=True)
        await asyncio.gather(*(self.stop_process(p) for p in list(self.processes.values())))
