# AGENT_SETUP.md — AI Agent 自动化部署与复现剧本

> [!IMPORTANT]
> 本剧本专供 **AI Coding Agent**（Antigravity、Claude Code、Codex、Cursor 等）在用户授权后接管本地复现任务时**按阶段严格执行**。
> 执行前请先阅读仓库根目录的 [`AGENTS.md`](AGENTS.md)，并严格遵守两条红线：
> 1. **先探测、再询问、后执行**：未经用户明确确认目标路径与选项，不得写入或改动用户系统配置与 Obsidian Vault。
> 2. **绝不泄露密钥或私人笔记**：只探测目录名和工具可执行状态；**严禁**打印 API Key 明文，**严禁**在未获授权时读取用户既有 Obsidian Vault 的私人笔记正文。

---

## 阶段 1：本机环境探测（只读探测）

在向用户提问前，先静默运行一组只读探测命令，汇总当前机器的真实条件：

### 1.1 操作系统与基础构建工具

```bash
uname -a
python3 --version || true
uv --version || true
node --version || true
command -v zip unzip curl || true
```

核对标准：
- `backend/pyproject.toml` 要求 **Python >= 3.11**（由 `uv` 管理虚拟环境与依赖）。
- `node` 用于运行前端 JS 语法检查（`node --check`）。
- `zip` 与 `unzip` 用于 `./scripts/build_xpi.sh` 打包并校验 `.xpi`。
- `scripts/install_launchagent.sh` **仅适用于 macOS LaunchAgent**；若为 Linux / WSL，后续改为使用 systemd 用户服务、tmux 或前台 `./scripts/run_backend.sh`。

### 1.2 Zotero 安装与 Profile 位置探测

```bash
# macOS
ls -d "/Applications/Zotero.app" 2>/dev/null || true
ls -d "$HOME/Library/Application Support/Zotero/Profiles/"* 2>/dev/null || true

# Linux
command -v zotero 2>/dev/null || true
ls -d "$HOME/.zotero/zotero/"* 2>/dev/null || true
```

核对标准：`plugin/manifest.json` 要求 Zotero 版本在 `6.999` ~ `10.0.*`（即 **Zotero 7 及以上**）。如未检测到 Zotero 7+，记录缺口并提示用户安装。

### 1.3 候选 Obsidian Vault 目录探测（仅列目录名）

```bash
ls -1 "$HOME/Documents" 2>/dev/null || true
ls -1 "$HOME/Library/Mobile Documents/iCloud~md~obsidian/Documents" 2>/dev/null || true
```

> [!CAUTION]
> **仅允许列出顶层目录名称**，用于向用户确认目标 Vault 路径；严禁递归读取用户既有 Vault 中的私人 Markdown 正文！

### 1.4 推理引擎与现有配置探测（脱敏）

```bash
# 1. Antigravity CLI (agy) 及现有 Hook 文件
command -v agy || ls -l "$HOME/.local/bin/agy" 2>/dev/null || true
test -f "$HOME/.gemini/config/hooks.json" && echo "hooks.json exists" || echo "hooks.json not found"

# 2. Codex CLI
command -v codex || ls -l "$HOME/.local/bin/codex" "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex" 2>/dev/null || true

# 3. Gemini / Vertex AI 环境变量（仅检测是否已设置，严禁输出变量值）
python3 -c '
import os
for k in ("GEMINI_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI", "GOOGLE_GENAI_USE_ENTERPRISE", "GOOGLE_CLOUD_PROJECT", "GOOGLE_CLOUD_LOCATION"):
    print(f"{k}:", "SET" if os.environ.get(k) else "UNSET")
'

# 4. 目标端口占用检查（默认 19835）
lsof -i :19835 2>/dev/null || ss -tlnp 2>/dev/null | grep 19835 || echo "Port 19835 free"
```

---

## 阶段 2：交互式信息采集（必须向用户确认）

将阶段 1 的探测摘要简明展示给用户，若缺少必需工具（如 `uv`、Python 3.11+、`zip` 或任何可用 AI 引擎）先给出安装指引并等待补齐；随后向用户一次性明确询问以下 **4 项配置决策**：

1. **目标 Obsidian Vault 路径**
   - 询问用户希望初始化到哪个本地文件夹（可以是全新空白目录，也可以是已有的 Obsidian Vault；支持 `~/` 与含空格路径）。
   - 明确向用户保证：`./scripts/init_vault.sh` 只补充缺失目录与模板文件，**绝不会覆盖任何已有笔记**。
2. **学科方向与 `AGENTS.md` 定制需求**
   - 说明仓库内置 `vault-template/` 预设为**生命科学 / 实验科学与课堂联动**场景（含 `wiki/literature-synthesis/`、`wiki/experimental-methods/`、`wiki/research-directions/`、`wiki/sources/` 下的生物学子分类，以及面向零生信基础学生的解释规则）。
   - 询问用户：**直接沿用生命科学模板**，还是需要**在初始化后的目标 Vault 中定制为其他学科**（如人文社科、计算机工程、经济管理等）？
3. **默认推理引擎（`default_engine`）**
   - 根据阶段 1 探测结果推荐可用引擎：
     - `antigravity_cli`（推荐默认，通过 `agy` 订阅账号登录，支持完整 `PreToolUse` 侧边栏审批卡片与会话续接）
     - `codex_cli`（通过 `codex login` 登录；支持 `read_only` 与 `workspace_auto` 两种权限模式）
     - `antigravity`（Antigravity Python SDK，需 `GEMINI_API_KEY` 或 Vertex AI 凭据）
     - `gemini`（直连 Gemini API，需 `GEMINI_API_KEY`）
   - 若用户选用 `agy` 或 `codex`，确认其已在本地终端完成登录（`agy` OAuth 登录或 `codex login`）。
4. **默认权限模式、后台自启与 Obsidian 插件偏好**
   - **权限模式（`permission_mode`）**：
     - `review`（推荐默认）：只读自动放行，写入与命令操作在 Zotero 侧边栏逐项审批
     - `read_only`：仅允许读取检索，禁止一切写入与命令
     - `workspace_auto`：自动放行工作区非 `raw/` 笔记写入，命令与 `raw/` 仍审批（若引擎为 `codex_cli`，对应侧边栏「Vault 可写」沙箱模式）
     - `full_auto`：免审批自动执行所有工具调用（不建议初学者开启）
   - **开机自启（仅 macOS）**：是否需要运行 `./scripts/install_launchagent.sh --install` 配置 LaunchAgent 后台常驻？
   - **Obsidian 社区插件**：是否希望参考 `vault-template/obsidian-plugins.example.json` 在 Obsidian 中启用推荐插件（`copilot`、`agent-client`）？

---

## 阶段 3：安全初始化 Obsidian Vault 骨架与学科定制

收到用户确认后，在仓库根目录执行 Vault 初始化（路径含空格务必用双引号包裹）：

### 3.1 预览与正式初始化

```bash
# 先执行 dry-run 预览（不创建任何文件）
./scripts/init_vault.sh --dry-run "<TARGET_VAULT_PATH>"
```

向用户确认 dry-run 摘要无异常（预期新建最多 39 个目录与 19 个模板文件，已有文件均标记 `[skip]`；`.gitkeep`、`.DS_Store` 和 `obsidian-plugins.example.json` 会被自动排除），然后正式执行：

```bash
./scripts/init_vault.sh "<TARGET_VAULT_PATH>"
```

验证初始化后关键结构存在：
- `<TARGET_VAULT_PATH>/AGENTS.md`
- `<TARGET_VAULT_PATH>/CLAUDE.md`
- `<TARGET_VAULT_PATH>/正式运行说明.md`
- `<TARGET_VAULT_PATH>/.agents/skills/`（包含 `expand-notes`、`note-approve`、`ingest-raw`、`approve-ingest`、`query-wiki`、`inspool`、`lint-wiki` 共 7 个技能目录及 `README.md`）
- `<TARGET_VAULT_PATH>/notes/{class,method,article}`
- `<TARGET_VAULT_PATH>/raw/{unprocessed,processed,assets}` 及 `raw/index.md`
- `<TARGET_VAULT_PATH>/wiki/{sources,literature-synthesis,experimental-methods,research-directions,meta}` 及 `wiki/index.md`、`wiki/log.md`

### 3.2 按用户学科定制（仅在目标 Vault 内修改）

> [!WARNING]
> **切勿为了某个用户的个人学科需求去修改仓库里的 `vault-template/`**；所有个性化修改必须发生在 `<TARGET_VAULT_PATH>` 内。

若用户在阶段 2 选择非生命科学学科或要求微调子分类：
1. 编辑 `<TARGET_VAULT_PATH>/AGENTS.md` 中的：
   - **「面向零基础读者的解释规则」**（调整目标读者背景、示例与需解释的术语类别）
   - **「已批准的示范分类」**（保持 `sources/`、`literature-synthesis/`、`experimental-methods/`（可映射为领域方法/工具实践）、`research-directions/` 四大顶层目录职责，更新其下子文件夹名称）
2. 同步在 `<TARGET_VAULT_PATH>/wiki/` 下建立对应的新子目录，并移除不需要的空白生命科学预设子文件夹（仅当它们为空且只属于本次刚初始化的骨架时）。
3. 严格遵守 Vault 规则：在 `<TARGET_VAULT_PATH>/wiki/meta/History/` 新增一条 `YYYY-MM-DD-HHmm-学科分类初始化定制.md` 记录，并更新 `wiki/meta/History/index.md` 与 `wiki/log.md`。

### 3.3 Obsidian 推荐插件提示（可选）

如果用户在阶段 2 希望启用推荐社区插件：
- 说明 `vault-template/obsidian-plugins.example.json` 仅包含 `["copilot", "agent-client"]`。
- 指导用户在 Obsidian 设置中关闭第三方插件安全模式并搜索安装 `Copilot` 与 `Agent Client`，或按需将其插件 ID 合并进 `<TARGET_VAULT_PATH>/.obsidian/community-plugins.json`（注意不要覆盖用户原有的已启用插件列表）。

---

## 阶段 4：配置 `config.json`、Hook 与后台 Bridge 服务

### 4.1 生成并校验 `config.json`

从 [`config.example.json`](config.example.json) 复制生成根目录 `config.json`（该文件已被 `.gitignore` 忽略）：

```bash
cp config.example.json config.json
```

写入用户确认的配置字段（完整可选字段定义见 `backend/app/config.py`）：

```json
{
  "host": "127.0.0.1",
  "port": 19835,
  "vault_path": "<EXPANDED_ABSOLUTE_VAULT_PATH>",
  "default_engine": "<CHOSEN_ENGINE>",
  "agy_path": null,
  "codex_path": null,
  "permission_mode": "<CHOSEN_PERMISSION_MODE>",
  "cli_timeout_seconds": 600,
  "gemini_model": "gemini-2.5-pro",
  "gemini_api_key_env": "GEMINI_API_KEY"
}
```

配置注意项：
- **`vault_path` 必须填写展开 `~/` 后的完整绝对路径**（`backend/app/config.py` 对 `vault_path` 不会自动展开 `~/`）。若阶段 2 中用户提供了以 `~/` 开头的路径，请直接复制阶段 3.1 `init_vault.sh` 末尾输出的 `Initialized Obsidian Vault at: ...` 绝对路径（或用 `realpath` / `cd && pwd` 展开后填入）。
- 若 `agy` 或 `codex` 不在默认 `PATH` / `~/.local/bin/` 下，填入绝对路径到 `agy_path` 或 `codex_path`（这两个 CLI 路径字段支持 `expanduser()`，但仍建议写绝对路径）。
- 若使用 `gemini` 或 `antigravity` SDK 引擎，**优先**让用户在 shell 环境变量导出 `GEMINI_API_KEY`（或 Vertex AI 环境变量），尽量避免把 API Key 明文写进 `config.json`；若用户坚持写入 `gemini_api_key`，提醒其切勿取消 `.gitignore` 对 `config.json` 的忽略。
- 可按需设置 `antigravity_model`、`codex_model` 或 `reasoning_effort`（`low` / `medium` / `high` / `xhigh` / `max`）。

### 4.2 注册 Antigravity CLI 审批 Hook（如选用或保留 `antigravity_cli`）

```bash
uv run --directory backend python ../scripts/configure_agy_hook.py
```

核对输出结果包含 `Zotero approval hook configured in .../.gemini/config/hooks.json`。注意必须保留 `--directory backend`，并传入相对路径 `../scripts/configure_agy_hook.py`。

### 4.3 运行后端单元测试验证依赖与环境

```bash
uv run --directory backend pytest
```

预期全部用例通过（0 failed）。

### 4.4 启动 Bridge 并验证接口就绪

- **方式 A（macOS 开机自启，推荐日常长期使用）**：
  ```bash
  # 先 dry-run 生成预览 plist 并查看内容
  ./scripts/install_launchagent.sh
  # 经用户确认后安装并加载
  ./scripts/install_launchagent.sh --install
  ```
  日志路径：`~/Library/Logs/zotero-obsidian-agent/stdout.log` 与 `stderr.log`。

- **方式 B（前台/独立终端运行，跨平台通用）**：
  ```bash
  ./scripts/run_backend.sh
  ```

等待几秒让后台完成引擎认证与模型探测，然后执行只读验证：

```bash
curl -s http://127.0.0.1:19835/health
curl -s http://127.0.0.1:19835/vault/status
```

验收指标：
- `/health` 返回 `"status": "ok"`、`"vault": { ..., "ready": true }`，且目标引擎的 `"ready": true`（若选用 `antigravity_cli`，确认 `"approval_hook": true` 与 `"has_auth": true`）。
- `/vault/status` 返回 `"vault.ready": true` 且 `"skills"` 列表包含 7 个核心技能。

---

## 阶段 5：构建并安装 Zotero 插件 `.xpi`

### 5.1 语法检查与打包

```bash
node --check plugin/bootstrap.js
node --check plugin/content/scripts/renderer.js
node --check plugin/content/scripts/main.js
./scripts/build_xpi.sh
```

预期输出：`Built XPI (... bytes): .../dist/zotero-obsidian-agent.xpi`（内含 `unzip -tq` 完整性校验）。

### 5.2 引导用户在 Zotero GUI 中安装插件

由于 Zotero 桌面端插件安装需 GUI 交互，向用户输出以下明确指引并等待用户完成点击：
1. 打开 **Zotero 7+**，在顶部菜单进入 **工具（Tools）→ 插件（Add-ons）**。
2. 点击右上角 **齿轮图标 → Install Add-on From File...（从文件安装插件）**。
3. 选择本仓库生成的 `dist/zotero-obsidian-agent.xpi`。
4. 回到 Zotero 主文献库，点击选中任意一条文献条目，在右侧边栏图标栏点击 **Obsidian Agent** 面板图标打开侧边栏。
5. 观察顶部状态指示点应为绿色 **「已连接」**，并显示当前 Vault 队列角标（如 `未处理 0`）。

---

## 阶段 6：端到端验收检查清单与常见故障排查

引导用户按顺序完成以下 5 项实机验收后，即可宣布复现成功：

### 验收检查清单

- [ ] **1. 健康状态与队列同步**：Zotero 侧边栏右上显示「已连接」，`curl -s http://127.0.0.1:19835/vault/status` 可识别 `.agents/skills/` 中的 7 个核心技能。
- [ ] **2. 只读检索与离线渲染**：选中一篇文献点击 **「Vault 问答」**（`query_wiki`），确认能携带当前文献上下文检索 Vault，Markdown 表格/公式/Mermaid 正常渲染，点击回答中的 `[[wiki/index]]` 或双链可直接跳转至 Obsidian 打开对应页面。
- [ ] **3. 会话持久化与历史恢复**：发送一轮对话后关闭/切换 Zotero 侧边栏，再点击顶部 **「历史」** 按钮，确认可按「当前文献 / 全部会话」查看并恢复历史消息与继续追问。
- [ ] **4. 工具审批卡片与 `pending_review` 闸门**：在 `<TARGET_VAULT_PATH>/raw/unprocessed/` 放入一篇测试网页剪藏（或通过 `note-approve` 生成测试副本），点击侧边栏 **「Ingest 待处理」**（`ingest_raw`）：
  - 若处于 `review` 模式且使用 `antigravity_cli` / `antigravity` / `gemini`，确认写文件时侧边栏弹出 **审批确认卡片**；测试点击「拒绝」时文件未被写入，点击「批准本次」或「本会话放行同类写操作」后正常落盘。
  - 确认结束后该条目 `processing_status` 停在 `pending_review`，仍在 `raw/unprocessed/` 中等待人工检查。
- [ ] **5. 人类批准归档**：人工核对来源页无误后，点击 **「批准归档」**（`approve_ingest`）并在确认后放行迁移，确认文件已整组移至 `raw/processed/` 且来源页 `raw_note` 链接同步修复。

### 常见故障排查

| 现象 / 报错 | 常见原因 | 排查与解决办法 |
| --- | --- | --- |
| 侧边栏红点「Bridge 未连接」 | 本地 Bridge 未启动或端口冲突 | 运行 `curl -s http://127.0.0.1:19835/health`；检查 `scripts/run_backend.sh` 或 macOS 日志 `~/Library/Logs/zotero-obsidian-agent/stderr.log` |
| `审批 Hook 尚未配置`（HTTP 503） | 未执行 Hook 注册脚本或 `~/.gemini/config/hooks.json` 路径不匹配 | 重新运行 `uv run --directory backend python ../scripts/configure_agy_hook.py` 并确认 `hooks.json` 中路径指向当前仓库的 `scripts/agy_approval_hook.py` |
| `agy` 显示未登录或探测失败 | 尚未在终端完成 Google OAuth 登录 | 在终端直接运行一次 `agy` 完成账号登录，随后重启 Bridge 触发重新探测 |
| `Vault 未就绪` | `config.json` 中 `vault_path` 写错、误写了未展开的 `~/`，或尚未运行 `init_vault.sh` | 检查 `config.json` 的 `vault_path` 是否为展开后的绝对路径（不能含 `~/`），且目录内存在 `AGENTS.md`、`raw/unprocessed/` 和 `.agents/skills/` |
| `Codex CLI` 下无法点「Ingest 待处理」等写按钮 | `codex_cli` 当前处于「只读」模式 | 在侧边栏权限下拉框切换为 **「Vault 可写」**（对应 `workspace_auto`），注意该模式下 Codex 沙箱写入不经过侧栏逐项审批卡片 |
| 点击 `[[双链]]` Obsidian 提示找不到库 | 系统内 Obsidian 尚未打开过该文件夹，或 Vault 文件夹名与 Obsidian 注册名不一致 | 插件默认按 `/health` 返回的 `vault_path` 末级目录名拼接 `obsidian://open?vault=...`；请先在 Obsidian 中通过「打开本地文件夹作为仓库」加载该 Vault 一次 |
| `init_vault.sh` 报 `Unexpected extra argument` | 目标 Vault 路径包含空格但未加引号 | 用双引号包裹路径：`./scripts/init_vault.sh "/path/to/My Obsidian Vault"` |
