# AGENTS.md — 仓库根目录 AI Agent 指南

> [!IMPORTANT]
> 本文件是 **代码与部署仓库（`zotero-obsidian-agent-workflow`）** 的入口规则，用于指导打开本仓库的 AI Agent 正确区分**「为用户一键复现工作流」**与**「插件 / Bridge / 模板二次开发」**两类任务。
> 如果你的目标是**在用户已初始化的 Obsidian Vault 内执行日常知识库维护**，请读取该 Vault 根目录下的 `AGENTS.md`（模板位于 `vault-template/AGENTS.md`），而不是本文件。

---

## 1. 先判定用户意图，再选择工作模式

当你（任意 AI Agent，如 Antigravity、Claude Code、Codex、Cursor 等）打开本仓库时，先判断用户属于以下哪种场景：

### 模式 A：为用户复现 / 部署整套 Zotero-Obsidian 工作流（最常见）

**典型触发词**：“帮我安装/部署/配置这套工作流”、“按 README 把 Zotero 和 Obsidian 接起来”、“帮我初始化 Vault”。

**强制执行规范**：
1. 完整阅读并严格按 [`AGENT_SETUP.md`](AGENT_SETUP.md) 的 **阶段 1 至阶段 6** 顺序执行。
2. **禁止静默跳过交互确认**：在修改用户系统或初始化 Vault 前，必须向用户确认目标 Vault 路径、学科定制需求、默认引擎与权限模式。
3. **禁止直接覆盖用户 Vault**：必须先执行 `./scripts/init_vault.sh --dry-run "<TARGET_VAULT_PATH>"` 预览，确认无误后再执行 `./scripts/init_vault.sh "<TARGET_VAULT_PATH>"`。
4. **严禁直接修改本仓库内的 `vault-template/` 来迎合某个用户个人的学科需求**：学科定制应在**初始化后的目标 Vault**（即用户实际使用的 `<TARGET_VAULT_PATH>/AGENTS.md` 与 `<TARGET_VAULT_PATH>/wiki/`）中进行，保持代码仓库干净。
5. **严禁读取用户既有 Obsidian Vault 中的私人笔记正文**：阶段 1 环境探测仅可列出候选 Vault 文件夹名，不得未经授权读取用户个人笔记或隐私资料。

---

### 模式 B：插件 / Bridge / 脚本 / 模板的二次开发

**典型触发词**：“修改侧边栏界面”、“新增模型引擎”、“调整审批逻辑”、“优化 `init_vault.sh` 或模板规则”。

**仓库所有权与职责划分**：
- `plugin/`：Zotero 7+ 插件代码（`manifest.json`、`bootstrap.js`、`prefs.js`、`content/scripts/main.js`、`content/scripts/renderer.js`、`content/styles/sidebar.css`、`content/vendor/` 离线静态库、`locale/`）。
- `backend/`：FastAPI 本地 Bridge（`app/main.py`、`app/config.py`、`app/prompts.py`、`app/vault.py`、`app/approvals.py`、`app/storage.py`、`app/engines/`）与 `tests/`。
- `scripts/`：环境工具与打包脚本（`init_vault.sh`、`run_backend.sh`、`configure_agy_hook.py`、`agy_approval_hook.py`、`build_xpi.sh`、`install_launchagent.sh`）。
- `vault-template/`：开源脱敏的 Obsidian Vault 三层模板与 `.agents/skills/` 7 个核心工作流技能。
- `README.md`、`AGENT_SETUP.md`、`AGENTS.md`、`docs/`：面向用户与外部 Agent 的文档体系。

**修改代码后的必跑验证清单**：
1. 插件 JS 语法检查：
   ```bash
   node --check plugin/bootstrap.js
   node --check plugin/content/scripts/renderer.js
   node --check plugin/content/scripts/main.js
   ```
2. 后端单元与 API 测试：
   ```bash
   uv run --directory backend pytest
   ```
3. Zotero `.xpi` 离线资源校验与打包：
   ```bash
   ./scripts/build_xpi.sh
   ```
4. 若修改了 `scripts/init_vault.sh` 或 `vault-template/`，必须在 `/tmp/` 下建立临时目录测试全新初始化与已有文件非覆盖行为（测试完成后清理临时目录）。
5. 涉及路径、配置字段、API 端点、脚本参数或 Skill 职责变更时，同步更新 `README.md`、`AGENT_SETUP.md` 与 `docs/` 对应章节。

---

## 2. 安全、隐私与提交底线

无论处于模式 A 还是模式 B，以下底线不可突破：
1. **绝不泄露私人配置与运行数据**：`config.json`、`backend/data/`、`*.sqlite`、`*.log`、`*.plist`、`dist/`、`*.xpi`、`.env.*` 均已由 `.gitignore` 排除，切勿强制 `git add` 或把个人路径、API Key、真实实验笔记正文写入任何被跟踪文件。
2. **本地网络与审批边界不可放宽**：修改 `backend/app/main.py` 或 `backend/app/approvals.py` 时，必须保留 `127.0.0.1` / `localhost` 主机限制、Zotero Origin 校验、`X-ZOA-Hook-Token` / `X-ZOA-Approval-Token` 鉴权，以及 `raw/` 与终端命令逐次确认的策略。
3. **Vault 原始正文只读边界不可破坏**：`backend/app/prompts.py`、`vault-template/AGENTS.md` 及 `.agents/skills/` 中的人类审阅闸门（`ingest-raw` 停在 `pending_review`、`approve-ingest` 需人工确认）是系统核心设计，不得擅自绕过。
