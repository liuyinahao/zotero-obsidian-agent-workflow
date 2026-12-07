---
type: meta
status: active
updated: 2026-12-07
related_sources: []
related_literature_synthesis: []
related_experimental_methods: []
related_research_directions: []
---

# 工作流总览

## 目的

本页总结本 Vault 的完整三层工作流、状态机流转规则及对应 `.agents/skills/` 命令，方便代理与用户稳定协作而不必每次重复口头约定。

## 底层变更与历史记录

变更 `AGENTS.md`、`.agents/skills/`、目录结构、默认保存路径、处理状态机、权限边界或插件/自动化配置时，必须在同一工作回合新增 `wiki/meta/History/YYYY-MM-DD-HHmm-简短主题.md`，并更新 [[wiki/meta/History/index]]。每份记录须包含变更时间、原设定、新设定、改动原因、影响范围与实际改动路径；历史记录只追加，发现错误时新建更正记录并链接原条目。

## 总流程

1. 课堂或实验方法笔记写入 `notes/class/`、`notes/method/`；整理时由 `expand-notes` 保留无前缀原始版，并在同名文件夹内创建和完善 `&` 前缀整理版，保持用户既有标题大纲不变。重点文献的共写阅读笔记位于 `notes/article/`，不套用 `&` 整理版流程。
2. 用户检查、返修并明确接受整理版后，可执行 `note-approve`。它保留原笔记与整理版不动，而在 `raw/unprocessed/note-approve/YYYY-MM-DD-HHmm-原笔记名/` 创建带 `origin_note` 的单篇 Raw 副本并登记队列，然后停止。
3. 所有网页剪藏（如 Safari / 浏览器版 Obsidian Web Clipper）先直接写入 `raw/unprocessed/` 根目录；处理前可用子文件夹把明确相关的已保存 clip 分成一批，需要保留的 PDF 与对应 Markdown 构成同一 ingest 单元。
4. 执行 `ingest-raw`，沉淀内容但不归档原始资料。`note-approve` 副本与网页剪藏共用同一状态机，且来源页回链原笔记；带 `*` 的重点文献另在 `notes/article/论文正式题目/` 建立与 Raw Markdown 同名的三栏共写笔记和独立 Markdown 报告，并与来源页互链。
5. 审阅本次分类落位、来源链接、双链和结论强度。
6. 审阅通过后执行 `approve-ingest`，将 Markdown 与关联附件一并移到 `raw/processed/`；批次目录整组保留，并同步修复旧 `raw/unprocessed/` 引用路径。
7. 日常问答优先通过 `query-wiki` 基于 Wiki 综合回答，而不绕过 Wiki 回到 `raw/` 做一次性总结。
8. 将高价值回答用 `inspool` 回填到最匹配的 Wiki 主题目录；明确关联重点文献时，再将单点简写追加到对应 `notes/article/` 共写笔记。
9. 定期执行 `lint-wiki`，检查证据链、状态一致性、目录规范与双链完整性。

## ingest 单元

默认处理单位不是固定“一篇”，而是一条 Markdown 剪藏及其关联附件：

- Web Clipper 新保存的 clip 直接进入 `raw/unprocessed/` 根目录，不按主题分类。
- 处理前可在 `raw/unprocessed/` 下新建子文件夹；同一子文件夹中的 Markdown 与关联附件优先组成一个 ingest 单元（单批次建议 2–5 篇）。
- 同名 PDF，或由 `attachments` / `ingest_group` 明确关联的附件，与 Markdown 组成同一单元。
- 若不存在批次子文件夹，按 `attachments`、`ingest_group`、用户指定和单篇的顺序选择；内容归类不确定时先询问用户。

## 重点 Clip 的外链阅读范围

- 剪藏标题去除尾部空白后以字面 `*` 结尾，表示**重点 Clip**。标题优先取 frontmatter 的 `title`，其次一级标题，再其次文件名（去除 `.md`）。
- 重点 Clip 会阅读正文和全部可访问的外链图片、PDF、表格/数据文件、视频及补充材料；参考文献中的链接不展开。若本地已有同一图片或附件，优先读取本地副本。
- 未带末尾 `*` 的**普通 Clip** 仅依据本地 Markdown 本体与 frontmatter 进行 ingest，不打开正文超链接，也不自动读取关联附件或远端材料；来源页须如实注明该证据范围。
- `*` 仅是处理范围标记，不得从 Raw 标题中删除；用户可明确要求对某篇普通 Clip 例外扩展材料范围。
- 代理另行下载文献图版或补充文件时，保存到 `raw/assets/` 内按文献 DOI 或稳定标识划分的子目录，并在对应来源页列出本地文件与原始出处。随 Markdown 同目录保存并关联的 ingest 附件继续留在该单元内成组归档，不拆入 `raw/assets/`。

## 重点文献共写笔记

- 仅重点 Clip 且内容为文献时，在 ingest 后创建 `notes/article/论文正式题目/`；其中共写笔记与 Raw Markdown 文件名完全相同（保留 `*`），并自动创建 `文献报告：论文正式题目.md`。共写笔记初始正文依次为 `# 研究灵感`、`# 重点概念`、`# 实验技能`；报告依 `read-paper`（或等效结构化报告模板）独立撰写，仅生成 Markdown。来源页与笔记、报告互链。
- `研究灵感` 以用户随读想法为主，代理谨慎补充并区分推测；`重点概念` 用于基础名词、细胞系、蛋白家族、模式生物基因型和术语释义；`实验技能` 用于图版解读、实验设计、方法、读数与证据边界。
- `inspool` 的 Wiki 长版照常沉淀；article 只追加一则更短、紧扣该文献的可读单点。代理每次在对应一级栏目下自拟具体的 `##` 二级标题后再写正文；资源入口也须有标题。保留用户已有文字，不覆盖同名笔记；无法确认文献对应关系时只写 Wiki，不猜测目标。

## 状态机

Raw 素材的状态流转如下：

- `unprocessed`
- `pending_review`
- `processed`

约束：

- `ingest-raw` 只会把 Raw 推进到 `pending_review`
- `approve-ingest` 才会把 Raw 推进到 `processed`
- 未经用户明确确认，绝对禁止从 `unprocessed` 直接进入 `processed`

## 7 个核心技能

| 技能 | 核心职责 | 状态/路径变化 |
| --- | --- | --- |
| `expand-notes` | 为 `notes/class/` 或 `notes/method/` 创建同名文件夹，保留无前缀原稿并补充 `&` 前缀整理版 | 不修改原始稿，不创建 Raw 副本 |
| `note-approve` | 用户明确接受整理版后，生成带 `origin_note` 的副本送入 Raw 队列 | 写入 `raw/unprocessed/note-approve/...`，状态为 `unprocessed` |
| `ingest-raw` | 提炼一个 Raw 单元，新建/更新来源页与主题页；重点文献新建 `notes/article/` 共写笔记与报告 | 状态推进为 `pending_review`，不迁移文件 |
| `approve-ingest` | 用户明确批准后核对来源页与索引，整组归档并修复旧 `raw/unprocessed/` 引用 | 状态推进为 `processed`，迁入 `raw/processed/` |
| `query-wiki` | 优先检索 `wiki/index.md` 与知识页综合回答，关键判断附本地来源锚点 | 只读查询（除非用户要求回填） |
| `inspool` | 将高价值问答回填至最匹配的 Wiki 主题页，及对应重点文献共写笔记单点 | 更新 Wiki 页面、索引与日志 |
| `lint-wiki` | 巡检孤立页、弱证据、失效链接、成组附件与 `pending_review` 积压 | 仅修复低风险链接/索引问题 |

## 图谱规则与分类审批

- `raw/`：原始资料层；`notes/article/`：重点文献共写阅读笔记与独立报告（不替代 Wiki 证据页）。
- `wiki/sources/`：图谱证据节点；`wiki/literature-synthesis/`、`wiki/experimental-methods/`、`wiki/research-directions/`：知识节点。
- 关键结论优先链接本地来源节点（`[[sources/某篇来源]]` 或 `[[sources/某篇来源#关键观点]]`），不将外部 URL 直接作为主要图谱边。
- 四个顶层目录的子分类清单见 `AGENTS.md` 的「Wiki 子分类与新增分类审批」章节，页面导航见 [[wiki/index]]。新增、拆分或重命名分类前必须先向用户申请获批；代理必须递归兼容用户自主整理的子文件夹，且分类变更不改变 Raw 审阅状态。

## 建议使用顺序

常规新资料处理：
1. 导入网页剪藏到 `raw/unprocessed/`，关联需保留的同单元 PDF
2. 运行 `ingest-raw`
3. 在 Obsidian 或 Zotero 侧边栏审阅新增/更新的 Wiki 页面
4. 审阅通过后运行 `approve-ingest`
5. 日常问答优先运行 `query-wiki`
6. 高价值问答运行 `inspool`
7. 周期性运行 `lint-wiki`

个人课堂/方法笔记沉淀：
1. 在 `notes/class/` 或 `notes/method/` 记录速记，按需运行 `expand-notes`
2. 用户检查并返修 `&` 整理版后运行 `note-approve`
3. 对进入 `raw/unprocessed/note-approve/` 的副本沿用上述第 2 至 7 步流程
