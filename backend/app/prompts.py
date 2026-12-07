"""Prompt construction for Obsidian Vault rules, skills, and Zotero context."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

ActionType = Literal["query_wiki", "ingest_raw", "approve_ingest", "inspool"]


class ZoteroContext(BaseModel):
    """Metadata of the currently selected Zotero item sent from the sidebar."""

    item_key: str | None = None
    title: str | None = None
    item_type: str | None = None
    creators: list[str] = Field(default_factory=list)
    date: str | None = None
    doi: str | None = None
    url: str | None = None
    abstract_note: str | None = None
    tags: list[str] = Field(default_factory=list)
    attachments: list[str] = Field(default_factory=list)
    selected_text: str | None = None

    def format_block(self) -> str:
        """Formats non-empty fields into a compact Markdown context block."""
        lines: list[str] = []
        if self.title:
            lines.append(f"- 标题: {self.title}")
        if self.item_type:
            lines.append(f"- 类型: {self.item_type}")
        if self.creators:
            lines.append(f"- 作者: {', '.join(self.creators)}")
        if self.date:
            lines.append(f"- 日期: {self.date}")
        if self.doi:
            lines.append(f"- DOI: {self.doi}")
        if self.url:
            lines.append(f"- URL: {self.url}")
        if self.tags:
            lines.append(f"- 标签: {', '.join(self.tags)}")
        if self.attachments:
            lines.append(f"- 本地附件: {', '.join(self.attachments)}")
        if self.item_key:
            lines.append(f"- Zotero Item Key: `{self.item_key}`")
        if self.abstract_note:
            abstract = self.abstract_note.strip()
            if len(abstract) > 1200:
                abstract = abstract[:1200] + "..."
            lines.append(f"- 摘要: {abstract}")
        if self.selected_text:
            excerpt = self.selected_text.strip()
            if len(excerpt) > 1500:
                excerpt = excerpt[:1500] + "..."
            lines.append(f"- 选中文本/批注摘录:\n> {excerpt}")

        if not lines:
            return ""
        return "【当前 Zotero 选中文献上下文】\n" + "\n".join(lines)


ACTION_GUIDANCE: dict[str, str] = {
    "query_wiki": (
        "请执行 `query-wiki` 工作流：先读取 `.agents/skills/query-wiki/SKILL.md`、"
        "`AGENTS.md` 与 `wiki/index.md`，优先检索 `wiki/literature-synthesis/`、"
        "`wiki/experimental-methods/`、`wiki/research-directions/` 与相关 `wiki/sources/`，"
        "基于已有 Wiki 回答用户问题；不要绕过 Wiki 仅靠 raw 做一次性总结。"
    ),
    "ingest_raw": (
        "请执行 `ingest-raw` 工作流：先读取 `.agents/skills/ingest-raw/SKILL.md`、"
        "`AGENTS.md`、`raw/index.md`、`wiki/index.md` 与 `wiki/log.md`，扫描 `raw/unprocessed/`。"
        "注意先说明预计处理的资料、内容判断与预计更新的页面；严格区分普通 Clip 与标题带 `*` 的重点 Clip；"
        "完成沉淀与索引更新后，务必将状态停在 `processing_status: pending_review`，"
        "绝不要自动归档或移动到 `raw/processed/`。"
    ),
    "approve_ingest": (
        "请执行 `approve-ingest` 工作流：先读取 `.agents/skills/approve-ingest/SKILL.md`、"
        "`AGENTS.md`、`raw/index.md` 与 `wiki/log.md`。"
        "若用户本次尚未明确指定要批准归档的具体 pending_review 单元，或尚未给出明确确认，"
        "请先列出当前处于 `pending_review` 的项目及对应来源页/索引核对情况，请用户明确确认后再执行迁移；"
        "切勿在未确认时直接移动文件或覆盖已有目标路径。"
    ),
    "inspool": (
        "请执行 `inspool` 工作流：先读取 `.agents/skills/inspool/SKILL.md`、"
        "`AGENTS.md` 与 `wiki/index.md`，将本轮高价值问答结论按规定格式沉淀回最匹配的 "
        "`wiki/literature-synthesis/`、`wiki/experimental-methods/` 或 `wiki/research-directions/` 页面，"
        "并在对应页面或 `notes/article/`（如适用）做好来源链接与索引/日志更新。"
    ),
}


def build_system_instructions(vault_path: Path) -> str:
    """Builds the base system prompt binding the agent to Vault rules."""
    return (
        f"你是运行在用户 Zotero 侧边栏中的 Obsidian Vault 科研知识库助手。\n"
        f"你的工作区根目录是：`{vault_path.resolve()}`。\n\n"
        "核心规则（必须严格遵守）：\n"
        "1. 在回答问题或操作 Vault 前，先读取 Vault 根目录的 `AGENTS.md`、`正式运行说明.md` 以及 `.agents/skills/` 下对应的 `SKILL.md`。\n"
        "2. 默认使用简体中文回答，遵循 `AGENTS.md` 中的“面向零基础读者的解释规则”与证据分层（区分来源事实、综合判断与待验证问题）。\n"
        "3. 基于 Obsidian Vault 回答问题时，优先检索和引用 `wiki/`（尤其是 `wiki/index.md`、`wiki/literature-synthesis/`、`wiki/experimental-methods/`、`wiki/research-directions/` 和 `wiki/sources/`），"
        "并在回答中附上 Obsidian 双链（如 `[[页面名]]`）或 Vault 内相对路径。\n"
        "4. `raw/` 是事实来源层：绝对不要修改、删减或重写 `raw/` 内 Markdown 的正文内容（仅可按规则更新流程性 frontmatter 字段与索引）。\n"
        "5. 审批安全红线：在用户明确同意并指定批准对象之前，绝对禁止把 `raw/unprocessed/` 的文件迁移到 `raw/processed/`。\n"
        "6. 如果更改了 Vault 底层规则、目录结构、skill 或状态机，必须按照 `AGENTS.md` 的底层变更留痕规定追加记录到 `wiki/meta/History/`；普通的问答、ingest、inspool 和 approve-ingest 不修改底层规则。\n"
        "7. 不要读取或操作当前 Vault 之外的任何本地文件，也不要虚构未经工具读取核实的文献内容或链接。\n"
    )


def build_user_prompt(
    message: str,
    action: ActionType | None = None,
    zotero_context: ZoteroContext | None = None,
) -> str:
    """Combines optional action guidance, Zotero selection context, and user message."""
    sections: list[str] = []

    if action and action in ACTION_GUIDANCE:
        sections.append(f"【指定工作流动作: {action}】\n{ACTION_GUIDANCE[action]}")

    if zotero_context is not None:
        ctx_block = zotero_context.format_block()
        if ctx_block:
            sections.append(ctx_block)

    user_text = message.strip()
    if user_text:
        sections.append(f"【用户指令/提问】\n{user_text}")
    elif action:
        sections.append("【用户指令/提问】\n请按上述指定工作流执行。")

    return "\n\n".join(sections)
