"""Tests for Obsidian Vault inspection and path safety checks."""

from pathlib import Path

import pytest

from app.vault import (
    VaultPathError,
    check_vault_health,
    list_skills,
    list_vault_dir,
    move_vault_entry,
    read_vault_file,
    resolve_vault_path,
    scan_raw_queue,
    search_vault_files,
    write_vault_file,
)


def _create_sample_vault(tmp_path: Path) -> Path:
    vault = tmp_path / "Obsidian Vault"
    (vault / ".agents" / "skills" / "query-wiki").mkdir(parents=True)
    (vault / "raw" / "unprocessed" / "batch-a").mkdir(parents=True)
    (vault / "raw" / "processed").mkdir(parents=True)
    (vault / "wiki").mkdir(parents=True)

    (vault / "AGENTS.md").write_text("# 规则\n默认中文\n", encoding="utf-8")
    (vault / ".agents" / "skills" / "query-wiki" / "SKILL.md").write_text(
        "---\nname: query-wiki\ndescription: 基于 Wiki 回答问题\n---\n# query-wiki\n",
        encoding="utf-8",
    )
    (vault / "raw" / "unprocessed" / "normal_clip.md").write_text(
        "---\ntitle: 普通剪藏\n---\n# 普通剪藏\n正文内容\n",
        encoding="utf-8",
    )
    (vault / "raw" / "unprocessed" / "batch-a" / "paper_one*.md").write_text(
        "---\ntitle: 重点文献*\nprocessing_status: pending_review\nattachments:\n  - paper.pdf\n---\n# 重点文献*\n",
        encoding="utf-8",
    )
    (vault / "wiki" / "index.md").write_text("# Wiki 目录\n- [[MLKL]]\n", encoding="utf-8")
    return vault


def test_vault_health_and_queue_scanning(tmp_path: Path) -> None:
    vault = _create_sample_vault(tmp_path)
    health = check_vault_health(vault)
    assert health["ready"] is True
    assert health["has_agents_md"] is True

    skills = list_skills(vault)
    assert [s.name for s in skills] == ["query-wiki"]

    queue = scan_raw_queue(vault)
    assert queue["counts"] == {"unprocessed": 1, "pending_review": 1}
    assert queue["unprocessed"][0]["relative_path"] == "raw/unprocessed/normal_clip.md"
    assert queue["pending_review"][0]["is_priority_clip"] is True
    assert queue["pending_review"][0]["batch_folder"] == "batch-a"
    assert queue["pending_review"][0]["attachments"] == ["paper.pdf"]


def test_vault_path_escape_blocked(tmp_path: Path) -> None:
    vault = _create_sample_vault(tmp_path)
    with pytest.raises(VaultPathError):
        resolve_vault_path(vault, "../outside.txt")
    with pytest.raises(VaultPathError):
        read_vault_file(vault, "../../etc/passwd")
    with pytest.raises(VaultPathError):
        write_vault_file(vault, "../evil.md", "boom")


def test_vault_read_search_write_and_safe_move(tmp_path: Path) -> None:
    vault = _create_sample_vault(tmp_path)
    listing = list_vault_dir(vault)
    assert any(item["name"] == "AGENTS.md" for item in listing)

    hits = search_vault_files(vault, "MLKL", folder="wiki")
    assert len(hits) == 1
    assert hits[0]["relative_path"] == "wiki/index.md"

    write_vault_file(vault, "wiki/note.md", "# 测试笔记\n内容\n")
    with pytest.raises(FileExistsError):
        write_vault_file(vault, "wiki/note.md", "覆盖", overwrite=False)

    moved = move_vault_entry(
        vault,
        "raw/unprocessed/normal_clip.md",
        "raw/processed/normal_clip.md",
    )
    assert moved["destination"] == "raw/processed/normal_clip.md"
    assert (vault / "raw" / "processed" / "normal_clip.md").exists()

    (vault / "raw" / "unprocessed" / "normal_clip.md").write_text("new", encoding="utf-8")
    with pytest.raises(FileExistsError):
        move_vault_entry(
            vault,
            "raw/unprocessed/normal_clip.md",
            "raw/processed/normal_clip.md",
        )
