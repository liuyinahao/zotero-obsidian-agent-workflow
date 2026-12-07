"""Configuration management for Zotero Obsidian Agent bridge."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.json"
DEFAULT_VAULT_PATH = str(Path.home() / "Documents" / "Obsidian Vault")

EngineName = Literal["antigravity_cli", "antigravity", "gemini", "codex_cli"]
PermissionMode = Literal["read_only", "review", "workspace_auto", "full_auto"]
ReasoningEffort = Literal["low", "medium", "high", "xhigh", "max"]
CodexReasoningEffort = Literal[ReasoningEffort, "none", "minimal", "ultra"]


class AppConfig(BaseModel):
    """Runtime configuration loaded from config.json and environment variables."""

    host: Literal["127.0.0.1", "localhost"] = "127.0.0.1"
    port: int = Field(default=19835, ge=1, le=65535)
    vault_path: Path = Field(default_factory=lambda: Path(DEFAULT_VAULT_PATH))
    default_engine: EngineName = "antigravity_cli"
    agy_path: Path | None = None
    codex_path: Path | None = None
    permission_mode: PermissionMode = "review"
    reasoning_effort: ReasoningEffort | None = None
    cli_timeout_seconds: int = Field(default=600, gt=0)
    sessions_path: Path = PROJECT_ROOT / "backend" / "data" / "sessions.sqlite"
    antigravity_model: str | None = None
    codex_model: str | None = None
    gemini_model: str = "gemini-2.5-pro"
    gemini_api_key_env: str = "GEMINI_API_KEY"
    gemini_api_key: str | None = None

    def resolve_gemini_api_key(self) -> str | None:
        """Returns configured API key from explicit value or environment."""
        if self.gemini_api_key and self.gemini_api_key.strip():
            return self.gemini_api_key.strip()
        env_name = self.gemini_api_key_env or "GEMINI_API_KEY"
        value = os.environ.get(env_name) or os.environ.get("GEMINI_API_KEY")
        return value.strip() if value and value.strip() else None

    def has_antigravity_auth(self) -> bool:
        """Checks whether Antigravity SDK authentication variables are present."""
        if self.resolve_gemini_api_key():
            return True
        vertex_enabled = os.environ.get("GOOGLE_GENAI_USE_VERTEXAI", "").lower() in ("true", "1")
        enterprise_enabled = os.environ.get("GOOGLE_GENAI_USE_ENTERPRISE", "").lower() in ("true", "1")
        has_project = bool(os.environ.get("GOOGLE_CLOUD_PROJECT") and os.environ.get("GOOGLE_CLOUD_LOCATION"))
        return bool((vertex_enabled or enterprise_enabled) and has_project)


def load_config(config_path: Path | None = None) -> AppConfig:
    """Loads configuration from JSON file with environment variable overrides."""
    path = config_path or Path(os.environ.get("ZOA_CONFIG_PATH", DEFAULT_CONFIG_PATH))
    raw_data: dict[str, object] = {}
    if path.exists():
        raw_data = json.loads(path.read_text(encoding="utf-8"))

    env_vault = os.environ.get("ZOA_VAULT_PATH")
    if env_vault:
        raw_data["vault_path"] = env_vault

    env_host = os.environ.get("ZOA_HOST")
    if env_host:
        raw_data["host"] = env_host

    env_port = os.environ.get("ZOA_PORT")
    if env_port:
        raw_data["port"] = int(env_port)

    env_engine = os.environ.get("ZOA_DEFAULT_ENGINE")
    if env_engine in ("antigravity_cli", "antigravity", "gemini", "codex_cli"):
        raw_data["default_engine"] = env_engine

    env_gemini_model = os.environ.get("ZOA_GEMINI_MODEL")
    if env_gemini_model:
        raw_data["gemini_model"] = env_gemini_model

    env_ag_model = os.environ.get("ZOA_ANTIGRAVITY_MODEL")
    if env_ag_model:
        raw_data["antigravity_model"] = env_ag_model

    env_perm = os.environ.get("ZOA_PERMISSION_MODE")
    if env_perm in ("read_only", "review", "workspace_auto", "full_auto"):
        raw_data["permission_mode"] = env_perm

    env_effort = os.environ.get("ZOA_REASONING_EFFORT")
    if env_effort in ("low", "medium", "high", "xhigh", "max"):
        raw_data["reasoning_effort"] = env_effort

    return AppConfig(**raw_data)
