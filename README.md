# Zotero Obsidian Agent Workflow

> 将 **Zotero 7+ 文献管理**、**本地 AI 推理引擎（Antigravity / Codex / Gemini）**、**三层结构化 Obsidian Vault** 与 **人类审批闸门** 打通为一体的科研知识工作流。

把零散的网页剪藏、PDF 论文、实验操作笔记与课堂速记，安全、可追溯地沉淀为带有证据锚点（`[[wiki/sources/...]]`）与人工确认边界的中文科研知识库；无需在终端、编辑器和文献软件之间反复横跳。

---

## 核心亮点

- **喂给你的 AI Agent 即可一键复现**：仓库内置标准化的 [`AGENTS.md`](AGENTS.md) 与分阶段部署剧本 [`AGENT_SETUP.md`](AGENT_SETUP.md)，支持 Antigravity、Claude Code、Codex、Cursor 等任意 Coding Agent 自动探测环境、安全初始化 Vault、配置 Bridge 与打包插件。
- **Zotero 侧边栏原生闭环**：在 Zotero 7+ 右侧边栏直接携带当前选中文献上下文（标题、作者、DOI、摘要、选中摘录、附件列表）发起 `Vault 问答`、`Ingest 待处理`、`批准归档` 与 `问题归档`，并将结果保存在本地 SQLite（`backend/data/sessions.sqlite`）。
- **双层人类审批闸门（Human-in-the-Loop）**：
  - **工具层**：`Antigravity CLI` 通过 `PreToolUse` Hook（`scripts/agy_approval_hook.py`）拦截写文件与命令操作并在 Zotero 侧边栏弹出「批准本次 / 本会话放行同类写操作 / 拒绝」确认卡片；`raw/` 操作与终端命令始终逐次确认，5 分钟超时自动拒绝。
  - **知识流转层**：`ingest-raw` 必停在 `pending_review`；仅在用户人工复核后执行 `approve-ingest` 才迁入 `raw/processed/`；`expand-notes` 绝不改动用户原始手记与标题大纲。
- **三层知识库 + 7 个标准 Agent Skills**：内置 [`vault-template/`](vault-template/) 骨架与 `.agents/skills/`（`expand-notes`、`note-approve`、`ingest-raw`、`approve-ingest`、`query-wiki`、`inspool`、`lint-wiki`），明确划分个人笔记层 `notes/`、只读来源层 `raw/` 与证据/知识图谱层 `wiki/`。
- **多引擎适配 + 离线富文本渲染**：支持 **Antigravity CLI（`agy` 账号登录）**、**Codex CLI（`codex`）**、**Antigravity Python SDK** 与 **Gemini API**；侧边栏内置离线 `markdown-it`、KaTeX 公式、Mermaid 流程图与 `[[Obsidian 双链]]` 一键跳转打开。

---

## 🤖 喂给你的 Agent 一键复现

如果你已经安装了任意 AI 编程/终端助手（如 **Antigravity**、**Claude Code**、**Codex**、**Cursor** 等），只需把下面这段 Prompt 复制发给它，即可自动接管完成环境检查、Vault 初始化、后端 Bridge 配置与 Zotero 插件打包：

```text
请帮我部署并复现开源仓库 https://github.com/liuyinahao/zotero-obsidian-agent-workflow （如本地尚未克隆，请先 `git clone https://github.com/liuyinahao/zotero-obsidian-agent-workflow.git` 到我指定的本地目录，或直接在当前仓库目录操作）。

请先完整阅读仓库根目录的 AGENTS.md 与 AGENT_SETUP.md，然后严格按照 AGENT_SETUP.md 的阶段 1 至阶段 6 执行：
1. 先只读探测我的本机环境（操作系统、Python >= 3.11、uv、Node.js、zip/unzip、Zotero、候选 Obsidian Vault 目录，以及可用的推理引擎 agy / codex / GEMINI_API_KEY），禁止未经确认读取私人笔记正文或覆盖任何已有文件。
2. 汇总探测结果后，向我逐项确认：目标 Obsidian Vault 路径、是否沿用生命科学模板或定制学科分类、默认推理引擎，以及默认权限模式 / 开机自启需求。
3. 使用 ./scripts/init_vault.sh --dry-run 预览确认后再正式初始化 Vault 骨架，随后配置 config.json、Hook（如使用 antigravity_cli）、运行 pytest 测试、启动 Bridge 并构建 dist/zotero-obsidian-agent.xpi。
4. 最后引导我在 Zotero 中加载 .xpi 并完成健康检查与端到端验收。
```

> [!TIP]
> 在交互确认阶段，Agent 会向你确认你的 Obsidian Vault 路径与学科方向。即使你已经有一个存放了大量私人笔记的现成 Obsidian Vault，[`scripts/init_vault.sh`](scripts/init_vault.sh) 也**只创建缺失的骨架目录与模板文件，绝不覆盖任何已有文件**。

---

## 适用人群与不适用人群

这套工作流并非「人人适用」，它为**长期重度文献阅读 + 结构化知识积累 + 保留人类控制权**而设计。详细场景画像与方案对比见 [适用人群与场景分析](docs/audience-and-scenarios.md)。

### 🟢 高度契合人群

- **高校 / 科研院所研究生、博士后与一线科研人员**：需要长期追踪细分领域文献、整理实验方法并反复交叉检索过往记录的研究者。
- **生命科学 / 生物医药 / 医学及相关实验学科学习者**：需要把「课堂速记（`notes/class/`）+ 实验方案与排错（`notes/method/`、`wiki/experimental-methods/`）+ 重点论文精读（`notes/article/`）+ 文献综合（`wiki/literature-synthesis/`）」联动为同一张证据网络（模板内置此场景完整示范与零生信基础解释规范）。
- **重度 Zotero + Obsidian 双持用户**：Zotero 管书目、PDF 与高亮，Obsidian 管双链图谱与长期沉淀，希望在 Zotero 侧边栏直接读写 Vault 并点击 `[[双链]]` 跳回 Obsidian。
- **重视数据安全与人类审批权的用户**：不希望 AI 在后台静默修改原始材料、删除文件或杜撰结论，希望每一步写入和归档都有 `pending_review` 复核闸门与工具审批卡片。

### 🟡 中高契合人群（轻量定制即可适用）

- **人文社科、计算机 / 工程、经管或跨学科研究者**：三层架构（`notes/` → `raw/` → `wiki/`）、7 个核心 Skill 以及 Zotero-Obsidian Bridge 完全学科无关；初始化 Vault 后，只需按 [`AGENT_SETUP.md`](AGENT_SETUP.md) 修改目标 Vault 的 `AGENTS.md` 中的读者设定与 `wiki/` 主题子分类即可使用。

### 🔴 明确不适合的人群与原因

- **只用纯云端一站式平台（如 Notion / 飞书 / 语雀）的用户**：本工作流围绕本地 Markdown 文件夹、本地 Obsidian Vault 与本地 Zotero 构建，不提供云端 SaaS 托管同步端。
- **不愿在本机配置任何命令行环境的用户**：部署需要本地安装 Python（>= 3.11）、`uv`、Node.js（检查脚本用）及 Zotero 桌面端，并运行本地 FastAPI Bridge（`127.0.0.1:19835`）。
- **追求「零干预全自动托管」的用户**：本系统刻意在 `expand-notes` → `note-approve`、`ingest-raw` → `pending_review` → `approve-ingest` 以及工具调用处设置了人工审阅边界；如果你希望把几百篇资料一键丢给 AI 静默全自动改写并归档而无需复核，这套闸门设计会让你觉得步骤繁琐。
- **仅需一次性总结单篇 PDF 而不打算建设长期知识库的用户**：若没有沉淀跨文献对比、方法演进与灵感关联的需求，直接使用单次对话工具更轻便。

---

## 工作流全景图

整个系统围绕 **个人笔记（`notes/`）**、**原始资料（`raw/`）** 与 **结构化知识（`wiki/`）** 三层架构运转，并由 **Zotero 侧边栏 + Bridge 工具审批闸门 + `pending_review` 人工复核** 保驾护航：

```mermaid
flowchart LR
    subgraph Collect["1. 资料采集与速记输入"]
        NoteInput["课堂速记 / 实验操作笔记\nnotes/class/ & notes/method/"]
        WebClip["Web Clipper 网页剪藏\n普通 Clip / 重点 Clip（标题带 *）"]
        ZoteroUI["Zotero 7+ 文献条目与选中摘录\n（注入 ZoteroContext 上下文）"]
    end

    subgraph NoteGate["2. 笔记整理与入库闸门"]
        Expand["expand-notes\n原稿移入同名文件夹不动\n仅完善 & 前缀整理版"]
        NoteApprove["note-approve\n人工接受整理版后\n生成带 origin_note 的副本"]
    end

    subgraph Queue["3. Raw 事实来源层（正文默认只读）"]
        Unprocessed["raw/unprocessed/\nprocessing_status: unprocessed"]
        Pending["raw/unprocessed/\nprocessing_status: pending_review"]
        Processed["raw/processed/\nprocessing_status: processed"]
    end

    subgraph Bridge["4. 知识提炼与安全闸门"]
        Ingest["ingest-raw\n普通 Clip 仅读本体\n重点 Clip 展开附件/PDF/图版"]
        ToolGate{"PreToolUse / ApprovalManager\n写入与命令审批卡片"}
        HumanReview{"人类人工复核\n检查分类、双链与证据强度"}
        Approve["approve-ingest\n整组迁移并修复旧路径引用"]
    end

    subgraph Wiki["5. Wiki 结构化知识层与共写区"]
        Sources["wiki/sources/\n单来源证据节点"]
        Topics["wiki/literature-synthesis/\nwiki/experimental-methods/\nwiki/research-directions/"]
        Article["notes/article/论文正式题目/\n三栏共写笔记 + 独立 Markdown 报告"]
    end

    subgraph Reuse["6. 日常消费、回填与巡检"]
        Query["query-wiki\n优先基于 Wiki 回答并附双链锚点"]
        Inspool["inspool\n高价值问答回填 Wiki 与共写单点"]
        Lint["lint-wiki\n孤立页、冲突、积压与断链巡检"]
    end

    NoteInput --> Expand --> NoteApprove --> Unprocessed
    WebClip --> Unprocessed
    ZoteroUI -.->|上下文联动| Ingest
    ZoteroUI -.->|上下文联动| Query

    Unprocessed --> Ingest
    Ingest --> ToolGate
    ToolGate -->|批准写入| Sources
    ToolGate -->|批准写入| Topics
    ToolGate -->|重点文献批准写入| Article
    Sources --> Pending
    Topics --> Pending
    Article --> Pending

    Pending --> HumanReview
    HumanReview -->|退回修改| Ingest
    HumanReview -->|明确批准| Approve
    Approve --> ToolGate
    ToolGate -->|逐次批准 raw 迁移| Processed

    Sources --> Query
    Topics --> Query
    Query --> Inspool
    Inspool --> Topics
    Inspool --> Article
    Wiki --> Lint
    Queue --> Lint
```

---

## 仓库目录结构

```text
zotero-obsidian-agent-workflow/
├── README.md                        # 本开源仓库说明首页
├── AGENT_SETUP.md                   # 给 AI Agent 执行的分阶段一键复现剧本
├── AGENTS.md                        # 仓库根目录 Agent 入口（区分工作流复现 vs 二次开发）
├── LICENSE                          # MIT 开源许可证
├── .gitignore                       # 排除 config.json、backend/data/、dist/、*.sqlite 等运行产物
├── config.example.json              # 本地 Bridge 配置模板
├── docs/
│   ├── audience-and-scenarios.md    # 适用人群画像、不适用边界与工作流方案对比
│   ├── architecture.md              # 插件、FastAPI Bridge、多引擎、Hook 审批与三层架构详解
│   └── workflow-walkthrough.md      # 基于生命科学实验与课堂样板的端到端实操走查
├── plugin/                          # Zotero 7+ 插件源码与离线渲染资源
│   ├── manifest.json                # 插件清单（v0.2.6，zotero-obsidian-agent@local.dev）
│   ├── bootstrap.js                 # Zotero 生命周期挂载脚本
│   ├── prefs.js                     # 默认首选项定义
│   ├── locale/                      # zh-CN / en-US 本地化字符串
│   └── content/
│       ├── icons/                   # 侧边栏图标
│       ├── scripts/                 # main.js（UI/会话/审批流）、renderer.js（Markdown/双链）
│       ├── styles/                  # sidebar.css 样式表
│       └── vendor/                  # 离线静态资源（markdown-it、KaTeX、Mermaid）
├── backend/                         # Python FastAPI 本地 Bridge 服务
│   ├── pyproject.toml               # 依赖声明（Python >= 3.11、FastAPI、pydantic、google-genai 等）
│   ├── uv.lock                      # uv 锁定依赖版本
│   ├── app/
│   │   ├── main.py                  # FastAPI 应用与全部 API 端点
│   │   ├── config.py                # AppConfig 配置与 ZOA_* 环境变量覆盖
│   │   ├── prompts.py               # Vault 规则提示词与 ZoteroContext 组装
│   │   ├── vault.py                 # 路径沙箱校验、Vault 健康检查、Raw 队列扫描
│   │   ├── approvals.py             # 会话内审批队列、白名单作用域与超时控制
│   │   ├── storage.py               # SQLite 会话与消息历史持久化
│   │   └── engines/                 # antigravity_cli / codex_cli / antigravity / gemini 引擎
│   └── tests/                       # pytest 自动化测试套件
├── scripts/                         # 初始化、Hook、服务启动与打包脚本
│   ├── init_vault.sh                # 安全初始化 Obsidian Vault 骨架（绝不覆盖已有文件）
│   ├── run_backend.sh               # 启动本地 FastAPI Bridge（默认 127.0.0.1:19835）
│   ├── configure_agy_hook.py        # 注册 Antigravity CLI PreToolUse Hook
│   ├── agy_approval_hook.py         # PreToolUse Hook 转发脚本（由 agy 自动调用）
│   ├── build_xpi.sh                 # 校验离线资源并打包 dist/zotero-obsidian-agent.xpi
│   └── install_launchagent.sh       # macOS LaunchAgent 开机自启配置脚本
└── vault-template/                  # 脱敏的 Obsidian Vault 三层模板与 7 个核心 Skills
    ├── AGENTS.md                    # Vault 内部知识库维护唯一核心规则入口
    ├── CLAUDE.md                    # 兼容入口（@AGENTS.md）
    ├── README.md                    # Vault 模板内部结构与插件说明
    ├── 正式运行说明.md              # 日常运行规范与隐私边界速览
    ├── obsidian-plugins.example.json # 推荐的 Obsidian 社区插件示例（copilot、agent-client）
    ├── .agents/skills/              # 7 个核心自研 Skill（SKILL.md）与技能说明 README.md
    ├── notes/                       # class/、method/、article/
    ├── raw/                         # unprocessed/、processed/、assets/、README.md、index.md
    └── wiki/                        # sources/、literature-synthesis/、experimental-methods/、research-directions/、meta/
```

---

## 手动快速开始

如果你倾向于自己逐步执行（或先了解部署细节），按以下 6 步即可完成本地运行：

### 1. 准备前置环境与克隆仓库

- **Python >= 3.11** 与 **[`uv`](https://docs.astral.sh/uv/)**
- **Zotero 7+**（`plugin/manifest.json` 兼容 `6.999` ~ `10.0.*`）与 **Obsidian**
- **Node.js**（用于 `node --check` 校验插件 JS）与 `zip` / `unzip`（用于构建 `.xpi`）
- **至少一种 AI 推理引擎**：
  - **推荐**：[Antigravity CLI (`agy`)](https://antigravity.google/docs/cli/tutorial/)（在终端运行一次 `agy` 完成 Google 账号登录）
  - **可选**：Codex CLI（在终端运行 `codex login`）
  - **备选**：`GEMINI_API_KEY` 或 Vertex AI 凭据（供 `gemini` 直连或 `antigravity` SDK 使用）

克隆仓库并进入根目录：

```bash
git clone https://github.com/liuyinahao/zotero-obsidian-agent-workflow.git
cd zotero-obsidian-agent-workflow
```

### 2. 安全初始化 Obsidian Vault

先使用 `--dry-run` 预览将创建的目录与模板文件，再正式初始化（如 Vault 路径含空格，务必加双引号；脚本绝不会覆盖目标目录中的任何既有文件）：

```bash
./scripts/init_vault.sh --dry-run "/path/to/your/Obsidian Vault"
./scripts/init_vault.sh "/path/to/your/Obsidian Vault"
```

> [!NOTE]
> `init_vault.sh` 会自动跳过 `.gitkeep`、`.DS_Store` 与 `vault-template/obsidian-plugins.example.json`。如需在 Obsidian 中配合 `copilot` / `agent-client` 插件，可参考 [`vault-template/README.md`](vault-template/README.md) 中的插件配置说明手动启用。

### 3. 配置本地 Bridge (`config.json`)

```bash
cp config.example.json config.json
```

编辑 `config.json`（该文件已在 `.gitignore` 中排除，不会提交到 Git），至少将 `vault_path` 改为你的真实 Obsidian Vault **完整绝对路径**（注意不要在 `vault_path` 中保留 `~/` 缩写，可直接取上一步 `init_vault.sh` 输出的 `Initialized Obsidian Vault at: ...` 路径）：

```json
{
  "host": "127.0.0.1",
  "port": 19835,
  "vault_path": "/path/to/your/Obsidian Vault",
  "default_engine": "antigravity_cli",
  "agy_path": null,
  "permission_mode": "review",
  "cli_timeout_seconds": 600,
  "gemini_model": "gemini-2.5-pro",
  "gemini_api_key_env": "GEMINI_API_KEY"
}
```

### 4. 配置审批 Hook（使用 `antigravity_cli` 时必需）

```bash
uv run --directory backend python ../scripts/configure_agy_hook.py
```

该命令会在 `~/.gemini/config/hooks.json` 注册 `zotero-obsidian-agent-approval` 条目并保留你的其他原有 Hook。此 Hook 仅在带有 `ZOA_SESSION_ID` 环境变量的 Bridge 会话内介入，**不会影响你在终端平时单独使用 `agy`**。

### 5. 启动 Bridge 服务与健康检查

```bash
# 验证后端单测（可选）
uv run --directory backend pytest

# 前台启动 Bridge（默认监听 127.0.0.1:19835）
./scripts/run_backend.sh
```

另开终端验证接口状态：

```bash
curl -s http://127.0.0.1:19835/health
```

**macOS 可选开机自启**：先 dry-run 生成预览文件，再传 `--install` 安装并加载 LaunchAgent（日志输出至 `~/Library/Logs/zotero-obsidian-agent/`）：

```bash
./scripts/install_launchagent.sh
./scripts/install_launchagent.sh --install
```

### 6. 构建并安装 Zotero 插件 `.xpi`

```bash
node --check plugin/bootstrap.js
node --check plugin/content/scripts/renderer.js
node --check plugin/content/scripts/main.js
./scripts/build_xpi.sh
```

随后打开 Zotero：**工具 → 插件（Add-ons） → 右上角齿轮 → Install Add-on From File...**，选择刚生成的 `dist/zotero-obsidian-agent.xpi`（也可直接从 [GitHub Releases](https://github.com/liuyinahao/zotero-obsidian-agent-workflow/releases) 下载对应版本的 `.xpi`）。切回文献库选中任意文献，在右侧边栏打开 **Obsidian Agent** 即可开始使用。

---

## 安全与隐私设计

1. **本地环回网络边界**：Bridge 服务仅允许绑定 `127.0.0.1` 或 `localhost`（通过 `TrustedHostMiddleware` 校验），CORS 仅放行 `chrome://zotero` 与 `resource://zotero`，并拦截浏览器跨站请求（`sec-fetch-site: cross-site`）。
2. **Vault 路径沙箱**：`backend/app/vault.py` 与 `ApprovalManager` 会对所有读写、迁移与目录操作做 `.resolve()` 与前缀边界检查，严禁访问 Vault 根目录以外的路径，且 `move_vault_entry` 严禁覆盖已有目标。
3. **非只读工具必须经过审批**：
   - `review`（默认）模式下，只读工具直接放行；写入 `wiki/*.md` 或 `notes/*.md` 时侧边栏支持「批准本次」或「本会话放行同类写操作」，而涉及 `raw/` 路径的操作与终端命令始终强制逐次确认；超过 300 秒未响应自动拒绝。
   - 使用 `X-ZOA-Hook-Token` 校验 Hook 来源，使用 `X-ZOA-Approval-Token` 校验前端决策来源，防止本地其他进程伪造审批结果。
   - 各引擎模式差异与安全边界详见 [系统与知识库架构详解](docs/architecture.md)。
4. **个人数据零入库承诺**：`.gitignore` 明确排除了 `config.json`、`backend/data/`、`*.sqlite`、`*.log`、`*.plist`、`dist/`、`*.xpi` 与 `.env.*`；`vault-template/` 中不包含任何真实实验数据、个人笔记内容、API Key 或本地私人路径。

---

## 文档导航

| 文档 | 内容说明 |
| --- | --- |
| [AGENT_SETUP.md](AGENT_SETUP.md) | 给 AI Agent 阅读与执行的 6 阶段自动化复现剧本（含探测、询问、初始化、配置、打包与排错） |
| [AGENTS.md](AGENTS.md) | 本仓库根目录 Agent 入口指南（区分「部署复现工作流」与「插件/后端二次开发」） |
| [docs/audience-and-scenarios.md](docs/audience-and-scenarios.md) | 适用人群与不适用人群深度画像、跨学科定制建议与常见方案横向对比 |
| [docs/architecture.md](docs/architecture.md) | Zotero 插件、FastAPI Bridge、多引擎、Hook 审批闸门与三层 Vault 状态机架构解析 |
| [docs/workflow-walkthrough.md](docs/workflow-walkthrough.md) | 基于生命科学实验与课堂笔记示范模板的日常联动实操走查 |
| [vault-template/README.md](vault-template/README.md) | Vault 模板结构、7 个核心 Skill 概览与推荐 Obsidian 插件配置说明 |

---

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。
