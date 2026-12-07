# Vault 工作流技能说明（`.agents/skills/`）

本目录存放遵循标准 Agent Skills 规范（`SKILL.md`）的工作流技能，供 Antigravity CLI（`agy`）、Codex CLI、Claude Code 及 Zotero Obsidian Agent 侧边栏按指令自动发现并执行。

## 一、7 个核心自研工作流技能

| Skill 名称 | 适用阶段 | 核心职责 | 状态与文件边界 |
| --- | --- | --- | --- |
| `expand-notes` | 课堂/实验笔记整理 | 为 `notes/class/` 或 `notes/method/` 创建同名文件夹，保留无前缀原始速记不动，仅完善 `&` 前缀整理版（严禁修改用户已有标题文字、层级与顺序） | 不自动复制至 `raw/`，不启动 ingest |
| `note-approve` | 笔记入库闸门 | 在用户明确接受返修后的 `&` 整理版后，生成带 `origin_note` 的副本送入 `raw/unprocessed/note-approve/YYYY-MM-DD-HHmm-原笔记名/`，并登记队列 | 停在 `unprocessed`，不创建 Wiki 页面 |
| `ingest-raw` | 知识提炼与入库 | 扫描 `raw/unprocessed/` 单元（按批次目录/同单元附件判定），区分普通 Clip 与结尾带 `*` 的重点 Clip；创建 `wiki/sources/` 与知识页；重点文献另建 `notes/article/论文正式题目/` 共写笔记与独立 Markdown 报告 | 状态推进为 `pending_review`，**严禁**移入 `raw/processed/` |
| `approve-ingest` | 人工复核放行 | 仅在用户明确批准某个 `pending_review` 单元后，核对来源页与索引，将 Markdown 及关联附件整组迁入 `raw/processed/`，并修复所有旧 `raw/unprocessed/` 引用与局部自检 | 状态推进为 `processed`，不大幅改写 Wiki 正文 |
| `query-wiki` | 知识库日常问答 | 优先读取 `wiki/index.md` 与 `wiki/` 三个主题目录及 `wiki/sources/` 综合回答，清晰区分来源事实、综合判断与待验证问题 | 只读查询，不绕过 Wiki 直接总结 `raw/` |
| `inspool` | 高价值回答沉淀 | 将跨来源比较或阶段结论回填到最匹配的 Wiki 主题目录（更新 `supports` / `contradicts`、双链、索引与日志）；明确对应重点文献时在 `notes/article/` 追加简短单点 | 遵循分类审批边界，不臆测未确认文献 |
| `lint-wiki` | 知识库健康巡检 | 检查孤立页、弱证据结论、冲突、失效双链、`notes/article/` 完整性、成组附件一致性及 `pending_review` 积压 | 仅修复低风险链接或索引问题；结构/迁移需报批 |

## 二、推荐安装的社区 / 生态辅助技能（按需选装）

除上述 7 个核心技能外，用户可按自身需要从社区安装下列通用辅助技能（**请勿将含有个人 API Key、个人数据库或私有配置的技能文件提交至公共模板**）：

- **`obsidian-markdown`**：帮助代理准确生成和校验 Obsidian Flavored Markdown 语法（`[[双链]]`、带锚点链接、Callout 提示块、YAML frontmatter、`==高亮==` 等）。
- **`obsidian-bases`**：用于在 Obsidian Bases（`.base` 视图）中按 `processing_status`、`type`、`topic` 自动聚合和筛选 `raw/` 与 `wiki/` 页面。
- **`json-canvas`**：用于生成和编辑 Obsidian Canvas（`.canvas`）可视化关系白板，将复杂信号通路、实验设计或文献脉络转为画布。
- **`copilot-*`（配合 Obsidian Copilot 插件）**：如使用仓库根目录 `obsidian-plugins.example.json` 中推荐的 `copilot` 插件，可结合社区 Copilot 辅助技能增强库内检索与对话，但切勿把个人向量库或 API 密钥写入 `.agents/skills/`。
- **`read-paper`（可选学术精读技能）**：当 `ingest-raw` 处理标题末尾带 `*` 的重点文献、或用户要求单独精读论文时，可调用 `read-paper` 的完整中文结构化框架生成 `notes/article/论文正式题目/文献报告：论文正式题目.md`；若未单独安装 `read-paper`，`ingest-raw` 亦会按照内置结构化报告要素（研究背景、核心发现、图表证据、实验方法、局限性与适用边界）完成独立报告。
