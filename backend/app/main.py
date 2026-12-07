"""FastAPI local bridge for the Zotero sidebar."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from contextlib import aclosing, asynccontextmanager
from typing import Any, Literal, get_args

from anyio import CancelScope
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from app import vault
from app.approvals import ApprovalManager
from app.config import AppConfig, CodexReasoningEffort, EngineName, PermissionMode, ReasoningEffort, load_config
from app.engines.antigravity_cli_engine import AntigravityCLIEngine, hook_configured
from app.engines.antigravity_engine import AntigravityEngine
from app.engines.base import AgentEvent, BaseEngine
from app.engines.codex_cli_engine import CodexCLIEngine
from app.engines.gemini_engine import GeminiEngine
from app.prompts import ActionType, ZoteroContext
from app.storage import SessionStore


class CreateSessionResponse(BaseModel):
    session_id: str
    default_engine: EngineName


class ChatStreamRequest(BaseModel):
    session_id: str | None = Field(default=None, min_length=1, max_length=128)
    message: str = ""
    engine: EngineName | None = None
    model: str | None = Field(default=None, max_length=120)
    reasoning_effort: CodexReasoningEffort | None = None
    permission_mode: PermissionMode | None = None
    action: ActionType | None = None
    approval_token: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    zotero_context: ZoteroContext | None = None


class RenameSessionRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class HookApprovalRequest(BaseModel):
    session_id: str
    tool_name: str = Field(min_length=1, max_length=200)
    args: dict[str, Any]


class ApprovalDecision(BaseModel):
    decision: Literal["approve", "session", "reject"]
    reason: str = Field(default="", max_length=500)


class BridgeRuntime:
    def __init__(self, config: AppConfig, engines: dict[str, BaseEngine] | None = None):
        self.config = config
        self.approvals = ApprovalManager()
        self.engines = engines or {
            "antigravity_cli": AntigravityCLIEngine(config),
            "antigravity": AntigravityEngine(config, self.approvals),
            "gemini": GeminiEngine(config, self.approvals),
            "codex_cli": CodexCLIEngine(config),
        }
        self.store = SessionStore(config.sessions_path)
        self.active = set()
        self.warm_sessions = set()

    def get_engine(self, name: EngineName) -> BaseEngine:
        if name not in self.engines:
            raise HTTPException(status_code=400, detail=f"不支持的引擎: {name}")
        return self.engines[name]


def _format_sse(event: AgentEvent) -> str:
    return f"data: {json.dumps(event.to_sse_dict(), ensure_ascii=False)}\n\n"


def create_app(config=None, engines=None) -> FastAPI:
    cfg = config or load_config()
    runtime = BridgeRuntime(cfg, engines)
    store = runtime.store
    approvals = runtime.approvals

    bg_tasks: set[asyncio.Task[Any]] = set()

    def _track_task(coro) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro)
        bg_tasks.add(task)
        task.add_done_callback(bg_tasks.discard)
        return task

    @asynccontextmanager
    async def lifespan(app):
        cli = runtime.engines.get("antigravity_cli")
        if isinstance(cli, AntigravityCLIEngine):
            _track_task(cli.probe_auth())
            _track_task(cli.list_models())
        codex = runtime.engines.get("codex_cli")
        if isinstance(codex, CodexCLIEngine):
            _track_task(codex.probe_auth())
        try:
            yield
        finally:
            pending = list(bg_tasks)
            for task in pending:
                task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
            for engine in runtime.engines.values():
                await engine.close_all()

    app = FastAPI(title="Zotero Obsidian Agent Bridge", version="0.2.0", lifespan=lifespan)
    app.state.runtime = runtime
    zotero_origins = ["chrome://zotero", "resource://zotero"]
    app.add_middleware(
        CORSMiddleware, allow_origins=zotero_origins,
        allow_methods=["GET", "PATCH", "POST", "DELETE"], allow_headers=["Content-Type", "X-ZOA-Approval-Token"],
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[
        "127.0.0.1", "localhost", *(["testserver"] if engines is not None else []),
    ])

    @app.middleware("http")
    async def block_web_origins(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin is not None and origin not in zotero_origins:
            return JSONResponse({"detail": "Bridge 只接受 Zotero 和本机客户端"}, status_code=403)
        if request.headers.get("sec-fetch-site") == "cross-site" and origin not in zotero_origins:
            return JSONResponse({"detail": "Bridge 拒绝跨站请求"}, status_code=403)
        return await call_next(request)

    @app.get("/health")
    async def health():
        cli = runtime.engines.get("antigravity_cli")
        if isinstance(cli, AntigravityCLIEngine) and cli.authenticated is False and cli.auth_probe is None:
            cli.authenticated = None
            _track_task(cli.probe_auth())
        return {
            "status": "ok",
            "host": cfg.host,
            "port": cfg.port,
            "default_engine": cfg.default_engine,
            "permission_mode": cfg.permission_mode,
            "antigravity_model": cfg.antigravity_model,
            "reasoning_effort": cfg.reasoning_effort,
            "vault": vault.check_vault_health(cfg.vault_path),
            "engines": {name: engine.status() for name, engine in runtime.engines.items()},
        }

    @app.get("/models")
    async def list_models(refresh: bool = False, engine: EngineName | None = None):
        cli = runtime.engines.get("antigravity_cli")
        codex = runtime.engines.get("codex_cli")
        model_catalogs = {}
        if engine is None or engine == "codex_cli":
            model_catalogs["codex_cli"] = (
                await codex.model_catalog(refresh=refresh) if isinstance(codex, CodexCLIEngine)
                else {"default_model": cfg.codex_model, "models": []}
            )
        if engine != "codex_cli":
            cli_models = await cli.list_models(refresh=refresh) if isinstance(cli, AntigravityCLIEngine) else []
            model_catalogs.update(other_model_catalogs(cli_models))
        return {
            "default_engine": cfg.default_engine,
            "default_permission_mode": cfg.permission_mode,
            "default_reasoning_effort": cfg.reasoning_effort,
            "engines": model_catalogs,
        }

    def other_model_catalogs(cli_models):
        sdk_models = [
            {"id": m["id"], "label": m["label"], "efforts": [], "variants": {}}
            for m in cli_models
        ]
        gemini_models = [
            {"id": "gemini-2.5-pro", "label": "Gemini 2.5 Pro", "efforts": [], "variants": {}},
            {"id": "gemini-2.5-flash", "label": "Gemini 2.5 Flash", "efforts": [], "variants": {}},
        ]
        if cfg.gemini_model and not any(m["id"] == cfg.gemini_model for m in gemini_models):
            gemini_models.insert(
                0, {"id": cfg.gemini_model, "label": cfg.gemini_model, "efforts": [], "variants": {}},
            )
        return {
            "antigravity_cli": {"default_model": cfg.antigravity_model, "models": cli_models},
            "antigravity": {"default_model": cfg.antigravity_model, "models": sdk_models},
            "gemini": {"default_model": cfg.gemini_model, "models": gemini_models},
        }

    @app.get("/vault/status")
    def vault_status():
        vault_health = vault.check_vault_health(cfg.vault_path)
        if not vault_health["exists"]:
            raise HTTPException(status_code=404, detail=f"Obsidian Vault 不存在: {cfg.vault_path}")
        return {
            "vault": vault_health,
            "queue": vault.scan_raw_queue(cfg.vault_path),
            "skills": [skill.to_dict() for skill in vault.list_skills(cfg.vault_path)],
        }

    @app.post("/sessions", response_model=CreateSessionResponse)
    async def create_session():
        session_id = uuid.uuid4().hex
        store.create(session_id, cfg.default_engine)
        return CreateSessionResponse(session_id=session_id, default_engine=cfg.default_engine)

    @app.get("/sessions")
    async def list_sessions(item_key: str | None = None):
        return store.list(item_key)

    @app.get("/sessions/{session_id}")
    async def get_session(session_id: str):
        session = store.get(session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="会话不存在")
        return session

    @app.patch("/sessions/{session_id}")
    async def rename_session(session_id: str, request: RenameSessionRequest):
        title = request.title.strip()
        if not title:
            raise HTTPException(status_code=422, detail="会话标题不能为空")
        if not store.rename(session_id, title):
            raise HTTPException(status_code=404, detail="会话不存在")
        return store.get(session_id, messages=False)

    @app.delete("/sessions/{session_id}")
    async def delete_session(session_id: str):
        if session_id in runtime.active:
            raise HTTPException(status_code=409, detail="会话正在生成，请先停止")
        store.delete(session_id)
        approvals.grants.pop(session_id, None)
        runtime.warm_sessions.discard(session_id)
        for engine in runtime.engines.values():
            await engine.reset_session(session_id)
        return {"status": "deleted", "session_id": session_id}

    @app.post("/approvals/wait")
    async def wait_approval(request: HookApprovalRequest, x_zoa_hook_token: str = Header(default="")):
        if not approvals.authorized(request.session_id, x_zoa_hook_token):
            raise HTTPException(status_code=403, detail="审批会话已失效")
        turn_perm = approvals.turn_permission_mode(request.session_id) or cfg.permission_mode
        if turn_perm == "read_only":
            return {"status": "rejected", "reason": "Zotero 当前为只读模式"}
        return await approvals.request(request.session_id, request.tool_name, request.args, cfg.vault_path)

    @app.post("/approvals/{approval_id}/decision")
    async def decide_approval(
        approval_id: str, request: ApprovalDecision, x_zoa_approval_token: str = Header(default=""),
    ):
        session_id = approvals.approval_session(approval_id)
        if session_id is None:
            raise HTTPException(status_code=404, detail="审批已结束")
        if not approvals.ui_authorized(session_id, x_zoa_approval_token):
            raise HTTPException(status_code=403, detail="需要发起本轮对话的侧边栏授权")
        try:
            result = approvals.decide(approval_id, request.decision, request.reason)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if result is None:
            raise HTTPException(status_code=404, detail="审批已结束")
        return result

    @app.get("/approvals/pending")
    async def pending_approvals(session_id: str, x_zoa_approval_token: str = Header(default="")):
        if not approvals.ui_authorized(session_id, x_zoa_approval_token):
            raise HTTPException(status_code=403, detail="需要发起本轮对话的侧边栏授权")
        return approvals.pending(session_id)

    @app.post("/chat/stream")
    async def chat_stream(request: ChatStreamRequest):
        session_id = request.session_id or uuid.uuid4().hex
        if session_id in runtime.active:
            raise HTTPException(status_code=409, detail="此会话仍在生成")
        existing = store.get(session_id)
        engine = runtime.get_engine(request.engine or (existing or {}).get("engine") or cfg.default_engine)
        if (engine.name != "codex_cli" and request.reasoning_effort is not None
                and request.reasoning_effort not in get_args(ReasoningEffort)):
            raise HTTPException(status_code=422, detail="当前引擎不支持该推理强度")
        if existing and existing["engine"] != engine.name:
            if existing["messages"]:
                raise HTTPException(status_code=409, detail="切换引擎前请新建会话")
            store.delete(session_id)
            existing = None
        cli = isinstance(engine, (AntigravityCLIEngine, CodexCLIEngine))
        if isinstance(engine, AntigravityCLIEngine) and not hook_configured():
            raise HTTPException(status_code=503, detail="审批 Hook 尚未配置")
        context = request.zotero_context.model_dump() if request.zotero_context else None
        effective_permission = request.permission_mode or cfg.permission_mode
        queue: asyncio.Queue[AgentEvent | None] = asyncio.Queue()

        async def pump(token):
            kwargs = {}
            text = request.message
            if cli or isinstance(engine, (AntigravityEngine, GeminiEngine)):
                kwargs.update(
                    model=request.model,
                    reasoning_effort=request.reasoning_effort,
                    permission_mode=effective_permission,
                )
            if cli:
                kwargs["conversation_id"] = (existing or {}).get("cli_conversation_id")
                if isinstance(engine, AntigravityCLIEngine):
                    kwargs["hook_token"] = token
            elif existing and existing["messages"] and session_id not in runtime.warm_sessions:
                transcript = json.dumps([
                    {field: msg[field] for field in ("role", "content", "action", "zotero_context")}
                    for msg in existing["messages"]
                ], ensure_ascii=False)
                text = f"【历史聊天记录，仅作为上下文】\n{transcript}\n\n【本轮提问】\n{text}"
            runtime.warm_sessions.discard(session_id)
            try:
                async with aclosing(engine.stream_chat(
                    session_id, text, request.action, request.zotero_context, **kwargs,
                )) as stream:
                    async for event in stream:
                        queue.put_nowait(event)
            except Exception as exc:
                queue.put_nowait(AgentEvent("error", f"流式响应异常: {exc}"))
            finally:
                queue.put_nowait(None)

        async def event_generator() -> AsyncIterator[str]:
            if session_id in runtime.active:
                yield _format_sse(AgentEvent("error", "此会话仍在生成"))
                return
            runtime.active.add(session_id)
            token = approvals.start(
                session_id, queue, request.approval_token, permission_mode=effective_permission,
            )
            answer = []
            thoughts = []
            tools = []
            decisions = {}
            worker = None

            def record(event):
                if event.type == "delta":
                    answer.append(event.content)
                elif event.type == "error":
                    answer.append(f"\n\n错误：{event.content}")
                elif event.type == "thought":
                    thoughts.append(event.content)
                elif event.type in {"tool_call", "tool_result"}:
                    tools.append(event.to_sse_dict())
                elif event.type in {"approval_request", "approval_update"}:
                    decisions[event.data["approval_id"]] = event.data
                if conversation_id := event.data.get("cli_conversation_id"):
                    store.set_conversation(session_id, conversation_id)
                if event.type == "done":
                    runtime.warm_sessions.add(session_id)

            try:
                store.create(session_id, engine.name)
                store.append(session_id, "user", request.message, action=request.action, zotero_context=context)
                worker = asyncio.create_task(pump(token))
                while True:
                    event = await queue.get()
                    if event is None:
                        break
                    record(event)
                    yield _format_sse(event)
            finally:
                approvals.finish(session_id, token)
                with CancelScope(shield=True):
                    try:
                        if worker is not None:
                            if not worker.done():
                                worker.cancel()
                            await asyncio.gather(worker, return_exceptions=True)
                            while not queue.empty():
                                event = queue.get_nowait()
                                if event is not None:
                                    record(event)
                            store.append(session_id, "assistant", "".join(answer), thoughts=thoughts,
                                         tools=tools, approvals=list(decisions.values()))
                            if not cli and session_id not in runtime.warm_sessions:
                                await engine.reset_session(session_id)
                    finally:
                        runtime.active.discard(session_id)

        return StreamingResponse(event_generator(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    return app


app = create_app()
