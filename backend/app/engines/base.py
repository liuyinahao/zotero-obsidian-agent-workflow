"""Base engine abstraction and unified streaming event protocol."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal

from app.prompts import ActionType, ZoteroContext

EventType = Literal["meta", "thought", "tool_call", "tool_result", "delta", "done", "error", "approval_request", "approval_update"]


@dataclass
class AgentEvent:
    """Normalized SSE payload emitted by all agent engines."""

    type: EventType
    content: str = ""
    data: dict[str, Any] = field(default_factory=dict)

    def to_sse_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"type": self.type, "content": self.content}
        if self.data:
            payload["data"] = self.data
        return payload


class BaseEngine(ABC):
    """Interface implemented by Antigravity and Gemini engines."""

    name: str

    @abstractmethod
    def status(self) -> dict[str, Any]:
        """Returns readiness and diagnostic info for /health."""

    @abstractmethod
    async def stream_chat(
        self,
        session_id: str,
        message: str,
        action: ActionType | None = None,
        zotero_context: ZoteroContext | None = None,
    ) -> AsyncIterator[AgentEvent]:
        """Streams normalized events for one conversation turn."""
        yield  # pragma: no cover

    @abstractmethod
    async def reset_session(self, session_id: str) -> None:
        """Closes and clears state for one session."""

    @abstractmethod
    async def close_all(self) -> None:
        """Releases all managed engine sessions on server shutdown."""
