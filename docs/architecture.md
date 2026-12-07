# 系统架构与安全设计详解

本文从 **客户端插件（`plugin/`）**、**本地 Bridge 与多引擎（`backend/`）**、**工具审批闸门（`PreToolUse` / `ApprovalManager`）** 以及 **三层知识库状态机（`vault-template/`）** 四个层面，拆解 `zotero-obsidian-agent-workflow` 的完整技术实现。

---

## 一、系统总体架构

系统采用 **全本地四层闭环** 设计：Zotero 桌面端侧边栏负责捕捉科研上下文与呈现交互界面，本地 FastAPI Bridge 负责鉴权、会话持久化、调度推理引擎与审批挂起，AI 引擎在 Obsidian Vault 目录内读写并遵循 `.agents/skills/`，最终知识沉淀落盘为标准 Markdown 文件供 Obsidian 打开浏览。

```mermaid
flowchart TB
    subgraph ZoteroApp["Zotero 7+ 桌面端 (plugin/)"]
        ZCtx["文献上下文提取\n(标题 / DOI / 摘要 / 附件 / 选中文本)"]
        SidebarUI["Obsidian Agent 侧边栏 (main.js)\n快捷按钮 / 权限切换 / 历史抽屉 / 审批卡片"]
        Renderer["离线渲染器 (renderer.js)\nmarkdown-it + KaTeX + Mermaid + obsidian:// 双链"]
    end

    subgraph Bridge["本地 FastAPI Bridge (127.0.0.1:19835, backend/app/)"]
        API["FastAPI 路由与安全中间件 (main.py)\nTrustedHost + Zotero CORS + 跨站拦截"]
        Prompts["提示词与上下文组装 (prompts.py)"]
        Approvals["ApprovalManager 审批队列 (approvals.py)"]
        VaultHelper["路径沙箱与队列扫描 (vault.py)"]
        SQLite["SessionStore (storage.py)\nbackend/data/sessions.sqlite"]
    end

    subgraph Engines["多推理引擎适配层 (backend/app/engines/)"]
        AgyCLI["antigravity_cli (agy)\nNDJSON 流 + PreToolUse Hook"]
        CodexCLI["codex_cli (codex)\nJSONL + read-only / workspace-write 沙箱"]
        AgySDK["antigravity SDK\nLocalAgentConfig + policy.ask_user"]
        GeminiAPI["gemini API\ngoogle-genai + 5 个沙箱工具函数"]
    end

    subgraph Vault["Obsidian Vault 三层本地仓库"]
        Notes["notes/ (class, method, article)"]
        Raw["raw/ (unprocessed, processed, assets)"]
        Wiki["wiki/ (sources, 3 大主题目录, meta)"]
        Skills[".agents/skills/ (7 个核心 Skill)"]
    end

    ZCtx --> SidebarUI
    SidebarUI -->|HTTP / SSE| API
    API -->|SSE 流| Renderer
    Renderer -->|obsidian://open| Vault

    API --> Prompts
    API --> Approvals
    API --> VaultHelper
    API --> SQLite

    API --> AgyCLI
    API --> CodexCLI
    API --> AgySDK
    API --> GeminiAPI

    AgyCLI -->|PreToolUse stdin/stdout| Approvals
    AgyCLI -->|读写工作区| Vault
    CodexCLI -->|读写工作区| Vault
    AgySDK -->|受控工具| Vault
    GeminiAPI -->|沙箱函数| Vault
```

---

## 二、客户端：Zotero 7+ 侧边栏插件（`plugin/`）

插件基于 Zotero 7+ 扩展规范（`plugin/manifest.json` 声明 `strict_min_version: "6.999"`、`strict_max_version: "10.0.*"`），通过 `bootstrap.js` 挂载右侧栏面板 `Obsidian Agent`：

1. **文献上下文采集（`main.js` + `prompts.py` 的 `ZoteroContext`）**：
   - 自动抽取当前选中文献的 `item_key`、`title`、`item_type`、`creators`、`date`、`doi`、`url`、`abstract_note`、`tags`、`attachments`（本地附件列表）与 `selected_text`（阅读器中选中文本或批注摘录），通过 `contextChip` 可切换是否附带到本轮对话，也支持不选文献进行纯 Vault 对话。
2. **4 个快捷动作按钮（`ACTION_DEFS`）**：
   - `query_wiki`（**Vault 问答**）：触发 `query-wiki` 技能，优先检索 `wiki/` 回答当前文献相关问题。
   - `ingest_raw`（**Ingest 待处理**）：触发 `ingest-raw` 技能处理 `raw/unprocessed/`，停在 `pending_review`。
   - `approve_ingest`（**批准归档**）：触发 `approve-ingest` 技能列出并确认归档 `pending_review` 单元。
   - `inspool`（**问题归档**）：触发 `inspool` 技能将高价值对话结论沉淀回 `wiki/` 及重点文献共写笔记。
3. **完全离线的富文本与双链跳转（`renderer.js` + `content/vendor/`）**：
   - 离线打包 `markdown-it`、`KaTeX`（含 `.woff2` 字体）与 `Mermaid`（使用独立 `render.html` / `render.js` 在生成结束后统一绘制 SVG，可切换源码）。
   - 为防止浏览回答时发出意外网络请求，Markdown 远程图片默认仅渲染为转义文本。
   - 对 `[[页面名]]`、`[[路径|别名]]`、`wiki/.../*.md`、`raw/.../*.md`、`notes/.../*.md` 以及指向 Vault 根目录的 `file://` URL，自动拼接为 `obsidian://open?vault=<vaultName>&file=<path>`（其中 `vaultName` 由 `GET /health` 返回的 `vault_path` 末尾目录名自动推导），点击后调用 `Zotero.launchURL(...)` 直接唤起 Obsidian 打开目标页面。
4. **首选项（`prefs.js`）**：
   - 支持在 Zotero 高级设置修改 `extensions.zotero.obsidianAgent.bridgeUrl`（默认 `http://127.0.0.1:19835`）、`defaultEngine`（`antigravity_cli`）、`model`、`reasoningEffort` 与 `permissionMode`（`review`）。

---

## 三、本地 Bridge 服务与 API（`backend/`）

Bridge 服务运行在 `127.0.0.1:19835`（通过 `./scripts/run_backend.sh` 启动），是整个系统的核心控制平面。

### 3.1 网络与访问安全边界（`backend/app/main.py`）

- **主机白名单（`TrustedHostMiddleware`）**：仅接受 `127.0.0.1` 与 `localhost` Host 头。
- **Zotero 来源隔离（`CORSMiddleware` + `block_web_origins`）**：CORS 仅放行 `chrome://zotero` 与 `resource://zotero`；任何携带普通网页 `Origin` 或 `sec-fetch-site: cross-site` 的浏览器跨站请求一律返回 HTTP `403`。
- **路径越界防护（`backend/app/vault.py`）**：`resolve_vault_path()` 对所有请求路径执行 `.resolve()` 校验，禁止任何逃逸出 `vault_path` 的读取、写入或移动；`move_vault_entry()` 发现目标已存在时直接抛错停止，绝不静默覆盖。

### 3.2 全部 REST 与 SSE 接口清单

| 方法与路径 | 用途说明 |
| --- | --- |
| `GET /health` | 返回 Bridge 状态、配置信息、Vault 健康检查及各引擎就绪状态（含 `approval_hook` 与 `has_auth`） |
| `GET /models` | 查询各引擎可用模型列表与支持的推理强度（支持 `?engine=...&refresh=1`） |
| `GET /vault/status` | 检查 Vault 目录结构完整度、扫描 `raw/unprocessed/` 队列计数（`unprocessed` / `pending_review`）及已安装的 `.agents/skills/` 列表 |
| `POST /sessions` | 创建空会话记录并返回 `session_id` |
| `GET /sessions` | 按更新时间倒序返回历史会话列表，支持 `?item_key=...` 按当前 Zotero 文献筛选 |
| `GET /sessions/{session_id}` | 加载指定会话的完整消息、思考过程、工具调用记录与审批结果 |
| `PATCH /sessions/{session_id}` | 重命名会话标题 |
| `DELETE /sessions/{session_id}` | 删除本地 SQLite 会话历史并重置对应引擎会话状态（运行中返回 `409`） |
| `POST /chat/stream` | 主对话端点，返回 `text/event-stream`（SSE 事件：`meta`、`thought`、`tool_call`、`tool_result`、`approval_request`、`approval_update`、`delta`、`done`、`error`） |
| `POST /approvals/wait` | 供 `PreToolUse` Hook 脚本调用并挂起等待用户决策（校验 `X-ZOA-Hook-Token`） |
| `POST /approvals/{approval_id}/decision` | 供 Zotero 侧边栏提交 `approve` / `session` / `reject` 决策（校验 `X-ZOA-Approval-Token`） |
| `GET /approvals/pending` | 查询指定会话当前等待中的审批项（校验 `X-ZOA-Approval-Token`） |

### 3.3 配置项与环境变量覆盖（`backend/app/config.py`）

除 `config.json`（参见 [`config.example.json`](../config.example.json)）外，`load_config()` 还支持以下环境变量覆盖与隐藏字段：

- **配置文件字段**：`host`、`port`、`vault_path`、`default_engine`、`agy_path`、`codex_path`、`permission_mode`、`reasoning_effort`、`cli_timeout_seconds`（默认 `600`）、`sessions_path`（默认 `backend/data/sessions.sqlite`）、`antigravity_model`、`codex_model`、`gemini_model`（默认 `gemini-2.5-pro`）、`gemini_api_key_env`（默认 `GEMINI_API_KEY`）、`gemini_api_key`。
- **环境变量覆盖**：`ZOA_CONFIG_PATH`、`ZOA_VAULT_PATH`、`ZOA_HOST`、`ZOA_PORT`、`ZOA_DEFAULT_ENGINE`、`ZOA_GEMINI_MODEL`、`ZOA_ANTIGRAVITY_MODEL`、`ZOA_PERMISSION_MODE`、`ZOA_REASONING_EFFORT`。

### 3.4 会话持久化（`backend/app/storage.py`）

对话历史存储在 `backend/data/sessions.sqlite`（目录权限 `0o700`，文件权限 `0o600`），包含 `sessions` 与 `messages` 两张表，记录用户消息、动作类型、`ZoteroContext`、模型输出、思考内容、工具调用、审批记录及 CLI 会话 ID（`cli_conversation_id`）。注意：删除插件历史仅清理本地 `sessions.sqlite`，CLI 工具本身的底层会话存储保持独立。

---

## 四、多推理引擎与工具审批闸门（`PreToolUse` + `ApprovalManager`）

### 4.1 四大引擎对比

| 引擎标识 | 底层实现 | 鉴权方式 | 工具审批与沙箱机制 |
| --- | --- | --- | --- |
| `antigravity_cli`（默认） | 调用本机 `agy` CLI（`--sandbox --disable-slash-commands --output-format stream-json`），支持 `--conversation` 续接 | 账号 OAuth 登录（自动剔除 `AGY_ADC_AUTH` 走订阅额度） | `toolPermission: "request-review"` + `~/.gemini/config/hooks.json` 中注册的 `PreToolUse` Hook（`scripts/agy_approval_hook.py`）对接 `ApprovalManager` |
| `codex_cli` | 调用 `codex -a never exec --json --ignore-user-config --skip-git-repo-check -C <vault>`，支持 `resume` 续接 | `codex login` | 仅支持 `read_only`（沙箱 `read-only`，仅允许 `query_wiki`）和 `workspace_auto`（「Vault 可写」，沙箱 `workspace-write`，**无需侧栏审批卡片**） |
| `antigravity` | `google.antigravity` Python SDK（`LocalAgentConfig`） | `GEMINI_API_KEY` 或 Vertex AI / Enterprise 环境变量 | 读写工具白名单 + `policy.ask_user` 对 `CREATE_FILE`、`EDIT_FILE` 与 `move_vault_entry` 接入 `ApprovalManager` |
| `gemini` | `google-genai` 直连函数调用（最多 `MAX_TOOL_ROUNDS = 12` 轮） | `GEMINI_API_KEY` | 内置 5 个路径沙箱工具函数，其中 `write_vault_file` 与 `move_vault_entry` 接入 `ApprovalManager` |

### 4.2 工具审批挂起与放行时序（以 `antigravity_cli` `review` 模式为例）

```mermaid
sequenceDiagram
    participant UI as "Zotero 侧边栏 (main.js)"
    participant Bridge as "FastAPI Bridge & ApprovalManager"
    participant Agy as "agy CLI 子进程"
    participant Hook as "agy_approval_hook.py (PreToolUse)"

    UI->>Bridge: "POST /chat/stream (含 approval_token)"
    Bridge->>Bridge: "生成本轮 hook_token, 启动异步 pump"
    Bridge->>Agy: "启动 agy (注入 ZOA_SESSION_ID, ZOA_HOOK_TOKEN, ZOA_PERMISSION_MODE)"
    Agy->>Hook: "调用只读工具 (如 read_file) -> stdin toolCall"
    Hook-->>Agy: "命中 READ_ONLY_TOOLS -> 直接返回 allow"
    Agy->>Hook: "调用写/命令工具 (如 write_file / run_command)"
    Hook->>Bridge: "POST /approvals/wait (携带 X-ZOA-Hook-Token)"
    Bridge->>Bridge: "判断 permission_mode 与本会话 scope 白名单"
    Bridge-->>UI: "SSE 推送 approval_request (含 approval_id, tool_name, target, allow_session)"
    Note over UI,Hook: "Hook 挂起等待最多 310s (Bridge 审批超时 300s 自动拒绝)"
    UI->>Bridge: "POST /approvals/{id}/decision (approve / session / reject + X-ZOA-Approval-Token)"
    Bridge-->>UI: "SSE 推送 approval_update"
    Bridge-->>Hook: "返回 approved 或 rejected"
    Hook-->>Agy: "stdout 返回 auto_approve 或 deny + reason"
```

关键安全设计细节：
1. **不影响日常终端使用 `agy`**：`scripts/agy_approval_hook.py` 入口首先检查环境变量 `ZOA_SESSION_ID`；若不存在（说明是用户在终端直接运行 `agy`），Hook 立即返回 `{"decision": "allow"}`，完全交回 `agy` 自身的权限策略。
2. **「本会话放行同类写操作」的严格作用域限制（`ApprovalManager.target_scope`）**：
   - 只有当工具属于 `EDIT_TOOLS`（`write_to_file`、`write_file`、`replace_file_content`、`multi_replace_file_content`、`edit_file`、`write_vault_file`），且目标路径位于 Vault 内 `wiki/` 或 `notes/` 一级子目录下、扩展名为 `.md`、且路径各段均不以 `.` 开头时，才允许授予 `(tool_name, "wiki"|"notes")` 级别的本会话放行（`allow_session = true`）。
   - **任何涉及 `raw/` 的操作、非 `.md` 文件、隐藏目录（如 `.agents/` / `.obsidian/`）以及所有终端命令（`run_command`），`allow_session` 永远为 `false`**，必须由用户在侧边栏逐次手动批准。
3. **4 种权限模式边界**：
   - `read_only`：所有写/命令操作直接被 Hook 与后端拒绝。
   - `review`（默认）：只读放行，写入与命令均弹出确认卡片。
   - `workspace_auto`：自动放行 `EDIT_TOOLS` 对 Vault 内非 `raw/`、非隐藏目录文件的编辑；`raw/` 操作、Vault 外路径和终端命令仍需逐次审批。（在 `codex_cli` 下对应「Vault 可写」沙箱模式）。
   - `full_auto`：Hook 与 `ApprovalManager` 自动放行所有工具调用（请仅在充分信任且已备份的临时场景下使用）。

---

## 五、三层知识库架构与状态机（`vault-template/`）

`vault-template/` 遵循「**个人速记与共写 → 只读事实来源 → 结构化知识图谱**」的三层分离原则：

```mermaid
stateDiagram-v2
    [*] --> 草稿速记: "notes/class/ 或 notes/method/"
    草稿速记 --> 整理版待确认: "expand-notes (保留原稿不动, 仅编 &整理版)"
    整理版待确认 --> unprocessed: "note-approve (人工接受后复制至 raw/unprocessed/note-approve/)"

    [*] --> unprocessed: "Web Clipper 剪藏 / 同单元 PDF 放入 raw/unprocessed/"
    unprocessed --> pending_review: "ingest-raw 提炼 Wiki 来源页/主题页\n(重点文献另建 notes/article/ 共写笔记+报告)"
    pending_review --> processed: "approve-ingest 人工明确确认后\n整组迁入 raw/processed/ 并修复旧路径"
    pending_review --> unprocessed: "人工退回返修 (未批准绝不移动文件)"
    processed --> [*]
```

### 各目录所有权与 7 个核心 Skill 职责映射

| 目录 | 定位与读写规则 | 关联核心 Skill |
| --- | --- | --- |
| `notes/class/`、`notes/method/` | 用户课堂速记与实验操作笔记；适用「原稿移入同名文件夹不动 + 仅编辑 `&` 前缀整理版」机制，严禁改动用户大纲 | `expand-notes`、`note-approve` |
| `notes/article/` | 标题带 `*` 的重点文献共写区（`论文正式题目/` 下包含与 Raw 同名的三栏共写笔记与 `文献报告：论文正式题目.md`） | `ingest-raw`、`inspool`、`lint-wiki` |
| `raw/unprocessed/`、`raw/processed/`、`raw/assets/` | **事实来源层（正文默认只读）**；仅允许迁移路径与更新流程 frontmatter（`processing_status`、`reviewed_at`、`processed_at`、`processed_into`、`ingest_group`、`attachments`、`origin_note`、`note_approved_at`） | `note-approve`、`ingest-raw`、`approve-ingest`、`lint-wiki` |
| `wiki/sources/` | **图谱证据节点**：单篇文献/课程/汇报的提炼摘要页与证据范围说明（含重点 Clip vs 普通 Clip 边界） | `ingest-raw`、`approve-ingest`、`query-wiki`、`lint-wiki` |
| `wiki/literature-synthesis/`、`wiki/experimental-methods/`、`wiki/research-directions/` | **图谱知识节点**：跨来源综合结论、实验方案与排错、机制假说与方向；必须用 `supports`/`contradicts` 链接本地 `sources/` | `ingest-raw`、`query-wiki`、`inspool`、`lint-wiki` |
| `wiki/meta/` | 存放 `workflow.md`、示范模板与 `History/` 底层变更审计日志 | 所有改变底层规则/分类的操作 |
