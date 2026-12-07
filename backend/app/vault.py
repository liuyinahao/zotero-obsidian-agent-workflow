"""Read-only inspection and path-safe helpers for the Obsidian Vault."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

EXCLUDED_DIRS = {".git", ".obsidian", ".trash", "node_modules", "__pycache__"}


class VaultPathError(ValueError):
    """Raised when a requested path escapes the configured Obsidian Vault."""


@dataclass(frozen=True)
class RawQueueEntry:
    """Represents a Markdown entry in raw/unprocessed."""

    relative_path: str
    title: str
    processing_status: str
    is_priority_clip: bool
    batch_folder: str | None
    attachments: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "relative_path": self.relative_path,
            "title": self.title,
            "processing_status": self.processing_status,
            "is_priority_clip": self.is_priority_clip,
            "batch_folder": self.batch_folder,
            "attachments": self.attachments,
        }


@dataclass(frozen=True)
class SkillInfo:
    """Metadata of an available Vault skill under .agents/skills."""

    name: str
    description: str
    relative_path: str

    def to_dict(self) -> dict[str, str]:
        return {
            "name": self.name,
            "description": self.description,
            "relative_path": self.relative_path,
        }


def resolve_vault_path(vault_path: Path, relative_path: str = "") -> Path:
    """Resolves a relative path safely inside the Vault root."""
    root = vault_path.resolve()
    cleaned = (relative_path or "").strip().lstrip("/")
    candidate = (root / cleaned).resolve()
    if candidate != root and root not in candidate.parents:
        raise VaultPathError(f"路径越界，禁止访问 Vault 之外的路径: {relative_path}")
    return candidate


def parse_frontmatter(text: str) -> dict[str, Any]:
    """Extracts YAML frontmatter dictionary from Markdown content."""
    if not text.startswith("---"):
        return {}
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    end_idx = None
    for idx in range(1, min(len(lines), 120)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}
    yaml_block = "\n".join(lines[1:end_idx])
    try:
        parsed = yaml.safe_load(yaml_block)
        return parsed if isinstance(parsed, dict) else {}
    except yaml.YAMLError:
        return {}


def _is_priority_clip(path: Path, frontmatter: dict[str, Any], body: str) -> bool:
    if path.stem.rstrip().endswith("*"):
        return True
    fm_title = str(frontmatter.get("title") or "").rstrip()
    if fm_title.endswith("*"):
        return True
    for line in body.splitlines()[:25]:
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].rstrip().endswith("*")
    return False


def check_vault_health(vault_path: Path) -> dict[str, Any]:
    """Verifies Vault directory structure without modifying any files."""
    resolved = vault_path.resolve() if vault_path.exists() else vault_path
    exists = vault_path.exists() and vault_path.is_dir()
    agents_md = (vault_path / "AGENTS.md").is_file()
    raw_unprocessed = (vault_path / "raw" / "unprocessed").is_dir()
    raw_processed = (vault_path / "raw" / "processed").is_dir()
    skills_dir = (vault_path / ".agents" / "skills").is_dir()
    return {
        "vault_path": str(vault_path),
        "resolved_path": str(resolved),
        "exists": exists,
        "has_agents_md": agents_md,
        "has_raw_unprocessed": raw_unprocessed,
        "has_raw_processed": raw_processed,
        "has_skills_dir": skills_dir,
        "ready": bool(exists and agents_md and raw_unprocessed and skills_dir),
    }


def list_skills(vault_path: Path) -> list[SkillInfo]:
    """Lists skills defined under .agents/skills/*/SKILL.md."""
    skills_root = vault_path / ".agents" / "skills"
    if not skills_root.is_dir():
        return []

    skills: list[SkillInfo] = []
    for skill_file in sorted(skills_root.glob("*/SKILL.md")):
        try:
            text = skill_file.read_text(encoding="utf-8")
        except OSError:
            continue
        fm = parse_frontmatter(text)
        name = str(fm.get("name") or skill_file.parent.name)
        description = str(fm.get("description") or "").strip()
        skills.append(
            SkillInfo(
                name=name,
                description=description,
                relative_path=str(skill_file.relative_to(vault_path)),
            )
        )
    return skills


def scan_raw_queue(vault_path: Path) -> dict[str, Any]:
    """Scans raw/unprocessed for unprocessed and pending_review entries."""
    unprocessed_dir = vault_path / "raw" / "unprocessed"
    unprocessed: list[dict[str, Any]] = []
    pending_review: list[dict[str, Any]] = []

    if not unprocessed_dir.is_dir():
        return {
            "unprocessed": unprocessed,
            "pending_review": pending_review,
            "counts": {"unprocessed": 0, "pending_review": 0},
        }

    md_files = sorted(
        p for p in unprocessed_dir.rglob("*.md") if p.is_file() and not p.name.startswith(".")
    )
    for md_path in md_files:
        try:
            text = md_path.read_text(encoding="utf-8")
        except OSError:
            continue
        fm = parse_frontmatter(text)
        status = str(fm.get("processing_status") or "unprocessed").strip() or "unprocessed"
        rel_path = str(md_path.relative_to(vault_path))
        rel_to_unprocessed = md_path.relative_to(unprocessed_dir)
        batch_folder = rel_to_unprocessed.parts[0] if len(rel_to_unprocessed.parts) > 1 else None
        raw_attachments = fm.get("attachments")
        attachments = (
            [str(item) for item in raw_attachments]
            if isinstance(raw_attachments, list)
            else []
        )
        title = str(fm.get("title") or md_path.stem)
        entry = RawQueueEntry(
            relative_path=rel_path,
            title=title,
            processing_status=status,
            is_priority_clip=_is_priority_clip(md_path, fm, text),
            batch_folder=batch_folder,
            attachments=attachments,
        ).to_dict()

        if status == "pending_review":
            pending_review.append(entry)
        else:
            unprocessed.append(entry)

    return {
        "unprocessed": unprocessed,
        "pending_review": pending_review,
        "counts": {
            "unprocessed": len(unprocessed),
            "pending_review": len(pending_review),
        },
    }


def list_vault_dir(vault_path: Path, relative_path: str = "") -> list[dict[str, Any]]:
    """Lists directory entries safely inside the Vault."""
    target = resolve_vault_path(vault_path, relative_path)
    if not target.exists():
        raise FileNotFoundError(f"目录不存在: {relative_path or '.'}")
    if not target.is_dir():
        raise NotADirectoryError(f"目标不是目录: {relative_path}")

    entries: list[dict[str, Any]] = []
    for item in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if item.name in EXCLUDED_DIRS or item.name.startswith(".DS_Store"):
            continue
        entries.append(
            {
                "name": item.name,
                "relative_path": str(item.relative_to(vault_path.resolve())),
                "is_dir": item.is_dir(),
            }
        )
    return entries


def read_vault_file(
    vault_path: Path,
    relative_path: str,
    start_line: int = 1,
    max_lines: int = 200,
) -> dict[str, Any]:
    """Reads text lines safely from a file inside the Vault."""
    target = resolve_vault_path(vault_path, relative_path)
    if not target.is_file():
        raise FileNotFoundError(f"文件不存在: {relative_path}")
    start = max(1, start_line)
    limit = max(1, min(max_lines, 500))
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    selected = lines[start - 1 : start - 1 + limit]
    return {
        "relative_path": str(target.relative_to(vault_path.resolve())),
        "start_line": start,
        "end_line": start + len(selected) - 1,
        "total_lines": len(lines),
        "content": "\n".join(selected),
    }


def search_vault_files(
    vault_path: Path,
    query: str,
    folder: str = "",
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Searches Markdown files inside the Vault by filename and content."""
    root = vault_path.resolve()
    search_root = resolve_vault_path(vault_path, folder)
    if not search_root.is_dir():
        return []

    needle = query.strip().lower()
    if not needle:
        return []

    results: list[dict[str, Any]] = []
    max_results = max(1, min(limit, 50))

    for md_file in sorted(search_root.rglob("*.md")):
        if any(part in EXCLUDED_DIRS for part in md_file.parts):
            continue
        rel = str(md_file.relative_to(root))
        try:
            text = md_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        matched_lines: list[dict[str, Any]] = []
        for idx, line in enumerate(text.splitlines(), start=1):
            if needle in line.lower():
                matched_lines.append({"line": idx, "text": line.strip()[:180]})
                if len(matched_lines) >= 3:
                    break

        if needle in rel.lower() or matched_lines:
            results.append(
                {
                    "relative_path": rel,
                    "matches": matched_lines,
                }
            )
            if len(results) >= max_results:
                break

    return results


def write_vault_file(
    vault_path: Path,
    relative_path: str,
    content: str,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Writes a Markdown/text file safely inside the Vault."""
    target = resolve_vault_path(vault_path, relative_path)
    if target.exists() and not overwrite:
        raise FileExistsError(f"目标文件已存在且未允许覆盖: {relative_path}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return {
        "relative_path": str(target.relative_to(vault_path.resolve())),
        "bytes_written": len(content.encode("utf-8")),
    }


def move_vault_entry(
    vault_path: Path,
    source_rel_path: str,
    dest_rel_path: str,
) -> dict[str, Any]:
    """Safely moves a file or folder inside the Vault without overwriting existing targets."""
    src = resolve_vault_path(vault_path, source_rel_path)
    dst = resolve_vault_path(vault_path, dest_rel_path)
    root = vault_path.resolve()

    if src == root:
        raise VaultPathError("禁止移动 Vault 根目录")
    if not src.exists():
        raise FileNotFoundError(f"源路径不存在: {source_rel_path}")
    if dst.exists():
        raise FileExistsError(f"目标路径已存在，按规则停止并禁止覆盖: {dest_rel_path}")

    dst.parent.mkdir(parents=True, exist_ok=True)
    src.rename(dst)
    return {
        "source": str(src.relative_to(root)),
        "destination": str(dst.relative_to(root)),
    }

