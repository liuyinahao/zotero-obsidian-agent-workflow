# Obsidian科研知识库模板（Vault Template）

本模板提供一套可直接投入使用的三层科研知识库骨架与 AI 代理工作流规范，适用于生命科学及需要「文献阅读 + 实验技能 + 课堂笔记」联动的科研/学习场景（亦可根据实际学科定制 `AGENTS.md` 中的分类与解释规则）。

## 三层目录架构

```text
.
├── AGENTS.md                 # 知识库唯一核心规则入口（所有 AI 代理必读）
├── CLAUDE.md                 # 兼容入口（@AGENTS.md）
├── 正式运行说明.md           # 日常运行约定与边界速览
├── .agents/skills/           # 7 个工作流技能（expand-notes / note-approve / ingest-raw / approve-ingest / query-wiki / inspool / lint-wiki）
├── notes/                    # 个人笔记与共写区
│   ├── class/                # 课堂速记与 &整理版
│   ├── method/               # 实验技能、操作流程与 &整理版
│   └── article/              # 重点文献三栏共写笔记与独立阅读报告
├── raw/                      # 事实来源层（正文默认只读）
│   ├── unprocessed/          # 网页剪藏与待处理材料入口
│   ├── processed/            # 经人工批准归档的已处理材料
│   ├── assets/               # 另行下载的文献图版与补充附件（按来源建子目录）
│   ├── README.md             # 原始资料区操作说明
│   └── index.md              # Raw 队列与处理状态索引
└── wiki/                     # AI 代理维护的结构化知识层
    ├── index.md              # Wiki 全局目录视图
    ├── log.md                # 按时间追加的操作日志
    ├── sources/              # 单篇来源证据摘要页（图谱证据节点）
    ├── literature-synthesis/ # 文献综合分析页
    ├── experimental-methods/ # 可复用实验方法与排错页
    ├── research-directions/  # 研究方向、灵感与验证假设页
    └── meta/                 # 工作流元信息、示例模板与底层变更历史
        ├── workflow.md
        ├── History/
        │   └── index.md
        └── templates/
            └── 生命科学实验与文献笔记示范模板.md
```

## 状态机与审批闸门

- **Raw 处理状态机**：`unprocessed` → `pending_review` → `processed`
  - `ingest-raw` 只能将条目推进至 `pending_review`，严禁自动归档。
  - 只有用户审阅 Wiki 结果并明确批准后，`approve-ingest` 才将文件移入 `raw/processed/` 并修复引用路径。
- **笔记入库闸门**：`expand-notes` 仅编辑 `&` 前缀整理版；只有用户返修确认后，`note-approve` 才复制生成 Raw 队列条目。
- **分类审批边界**：新页面优先归入 `AGENTS.md` 已批准的子分类；若需新增、拆分或重命名分类目录，必须先向用户申请获批。

## 核心工作流技能

7 个核心工作流技能位于 `.agents/skills/`，详细说明与推荐的社区辅助技能见 [`.agents/skills/README.md`](.agents/skills/README.md)：

1. `expand-notes`：保留原始速记并创建 `&` 前缀整理版（保持既有标题大纲不变）
2. `note-approve`：将用户确认的 `&` 整理版复制送入 `raw/unprocessed/note-approve/`
3. `ingest-raw`：读取待处理单元，沉淀为证据页与主题页（重点文献同步建共写笔记与报告），停在 `pending_review`
4. `approve-ingest`：用户确认后归档至 `raw/processed/` 并修复所有旧路径双链
5. `query-wiki`：优先基于 `wiki/` 回答问题并附上本地来源锚点
6. `inspool`：将高价值问答回填至对应 Wiki 主题页及重点文献共写笔记
7. `lint-wiki`：巡检证据链、孤立页、失效双链、成组附件及状态一致性

## Obsidian 插件配置说明（`obsidian-plugins.example.json`）

- 模板目录中的 `obsidian-plugins.example.json`（初始化到真实 Vault 时不包含 `.obsidian/` 私有凭据文件，请按需手动启用）列出了推荐配合使用的 Obsidian 社区插件 ID：
  - `copilot`：Obsidian Copilot，用于在库内辅助语义问答与上下文检索。
  - `agent-client`：用于在 Obsidian 侧支持本地代理交互客户端。
- **配置方法**：在 Obsidian 的「设置 → 第三方插件」中关闭安全模式并搜索安装上述插件，或将 `obsidian-plugins.example.json` 复制为目标 Vault 的 `.obsidian/community-plugins.json` 后在 Obsidian 内重启加载。
- **隐私安全提醒**：切勿将包含 API Key、个人对话记录或云端同步凭据的 `.obsidian/plugins/*/data.json` 提交到任何公共 Git 仓库。
