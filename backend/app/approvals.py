"""Approval queue scoped to active turns, with narrowly scoped session grants."""

import asyncio
import json
import secrets
from pathlib import Path

from app.engines.base import AgentEvent

EDIT_TOOLS = {
    "write_to_file", "write_file", "replace_file_content", "multi_replace_file_content",
    "edit_file", "write_vault_file",
}


class ApprovalManager:
    def __init__(self, timeout=300):
        self.timeout = timeout
        self.turns = {}
        self.requests = {}
        self.grants = {}

    def start(self, session_id, queue, ui_token=None, permission_mode="review"):
        token = secrets.token_urlsafe(32)
        self.turns[session_id] = (token, queue, ui_token or secrets.token_hex(32), permission_mode)
        return token

    def turn_permission_mode(self, session_id):
        turn = self.turns.get(session_id)
        return turn[3] if turn else None

    def authorized(self, session_id, token):
        turn = self.turns.get(session_id)
        return bool(turn and secrets.compare_digest(turn[0].encode(), token.encode()))

    def ui_authorized(self, session_id, token):
        turn = self.turns.get(session_id)
        return bool(turn and secrets.compare_digest(turn[2].encode(), token.encode()))

    def approval_session(self, approval_id):
        entry = self.requests.get(approval_id)
        return entry[0]["session_id"] if entry else None

    def emit(self, session_id, record, event_type):
        turn = self.turns.get(session_id)
        if turn:
            turn[1].put_nowait(AgentEvent(event_type, record["tool_name"], record.copy()))

    @staticmethod
    def _vault_relative_path(args, root):
        root = Path(root).resolve()
        value = next((args[key] for key in ("TargetFile", "AbsolutePath", "Path", "path", "file_path", "relative_path", "source_rel_path")
                      if isinstance(args.get(key), str)), None)
        if value is None:
            return None, None
        target = (root / value).resolve()
        if not target.is_relative_to(root):
            return str(target), None
        return target.relative_to(root), True

    @classmethod
    def target_scope(cls, tool, args, root):
        rel, inside = cls._vault_relative_path(args, root)
        if rel is None:
            return "", None
        if not inside:
            return rel, None
        scope = None
        if (
            tool in EDIT_TOOLS and len(rel.parts) > 1 and rel.parts[0] in {"wiki", "notes"}
            and rel.suffix.lower() == ".md"
            and not any(part.startswith(".") for part in rel.parts)
        ):
            scope = (tool, rel.parts[0])
        return rel.as_posix(), scope

    @classmethod
    def _is_workspace_auto_allowed(cls, tool, args, root):
        if tool not in EDIT_TOOLS:
            return False
        rel, inside = cls._vault_relative_path(args, root)
        if not inside or rel is None or not rel.parts:
            return False
        if rel.parts[0] == "raw":
            return False
        return not any(part.startswith(".") for part in rel.parts)

    async def request(self, session_id, tool, args, root):
        turn = self.turns.get(session_id)
        if turn is None:
            return {"status": "rejected", "reason": "会话已结束"}
        permission_mode = turn[3]
        if permission_mode == "read_only":
            return {"status": "rejected", "reason": "Zotero 当前为只读模式"}
        target, scope = self.target_scope(tool, args, root)
        approval_id = secrets.token_urlsafe(18)
        record = {
            "approval_id": approval_id, "session_id": session_id, "tool_name": tool,
            "target": target, "preview": json.dumps(args, ensure_ascii=False, indent=2),
            "allow_session": scope is not None, "status": "pending",
        }
        if permission_mode == "full_auto":
            record.update(status="approved", reason="当前为完全自动权限模式")
            self.emit(session_id, record, "approval_update")
            return record
        if permission_mode == "workspace_auto" and self._is_workspace_auto_allowed(tool, args, root):
            record.update(status="approved", reason="工作区写入已自动放行")
            self.emit(session_id, record, "approval_update")
            return record
        if scope and scope in self.grants.get(session_id, set()):
            record.update(status="approved", reason="已按本会话授权放行")
            self.emit(session_id, record, "approval_update")
            return record

        future = asyncio.get_running_loop().create_future()
        self.requests[approval_id] = (record, scope, future)
        self.emit(session_id, record, "approval_request")
        try:
            return await asyncio.wait_for(asyncio.shield(future), self.timeout)
        except TimeoutError:
            return self.resolve(approval_id, "timeout", "审批超时")
        finally:
            if approval_id in self.requests:
                self.resolve(approval_id, "rejected", "审批连接已关闭")

    def resolve(self, approval_id, status, reason):
        record, _, future = self.requests.pop(approval_id)
        record.update(status=status, reason=reason)
        future.set_result(record)
        self.emit(record["session_id"], record, "approval_update")
        return record

    def decide(self, approval_id, decision, reason):
        entry = self.requests.get(approval_id)
        if entry is None:
            return None
        record, scope, _ = entry
        if decision == "session":
            if scope is None:
                raise ValueError("此操作必须逐次确认")
            self.grants.setdefault(record["session_id"], set()).add(scope)
        return self.resolve(approval_id, "rejected" if decision == "reject" else "approved", reason)

    def pending(self, session_id=None):
        return [record.copy() for record, _, _ in self.requests.values()
                if session_id is None or record["session_id"] == session_id]

    def finish(self, session_id, token):
        if self.authorized(session_id, token):
            for record in self.pending(session_id):
                self.resolve(record["approval_id"], "rejected", "会话已停止")
            self.turns.pop(session_id, None)
