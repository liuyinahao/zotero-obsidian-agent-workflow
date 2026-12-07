# 日常工作流实操走查（生命科学示例）

本文以仓库内置 [`vault-template/wiki/meta/templates/生命科学实验与文献笔记示范模板.md`](../vault-template/wiki/meta/templates/生命科学实验与文献笔记示范模板.md) 为蓝本，通过 4 个典型日常场景，完整走查 **Zotero + Obsidian + 7 个核心 Skill + 人类审批闸门** 是如何协同工作的。

> [!NOTE]
> 以下所有路径与操作步骤均严格对应 `vault-template/` 脱敏模板与真实插件功能；你可以直接在初始化后的个人 Vault 中按相同流程演练。

---

## 场景 1：实验技能与课堂速记整理 → 入库队列（`expand-notes` → `note-approve`）

### 第 1 步：只管快速记下原始笔记

实验间隙或上课时，你无需顾忌排版，直接在对应目录建一个普通 Markdown 文件，用 `：` 留白标记需要 AI 事后补充的位置：

- **实验笔记示例**：`notes/method/Western_Blot标准操作.md`
  - 记下核心电压（80 V / 120 V）、转膜条件、高背景排查思路，以及不确定的高蛋白转膜细节。
- **课堂笔记示例**：`notes/class/细胞信号转导-第1讲.md`
  ```markdown
  # 第1讲：受体酪氨酸激酶（RTK）与 MAPK 级联

  ## 核心通路骨架
  - 生长因子结合受体胞外域引发二聚化与胞内激酶域交叉自磷酸化
  - 磷酸化酪氨酸位点招募接头蛋白与下游效应分子：

  ## 课堂疑问与实验对照思考
  - 如何区分通路激活是配体依赖还是受体自发二聚化：
  ```

### 第 2 步：运行 `expand-notes` 生成不可变大纲的 `&` 整理版

向代理（终端 CLI 或支持 Vault 的客户端）发出指令，例如：“请使用 `expand-notes` 整理 `notes/method/Western_Blot标准操作.md`”。代理将严格执行：

1. 在 `notes/method/` 下自动创建同名文件夹 `notes/method/Western_Blot标准操作/`；
2. 把你手写的原稿移入该文件夹保持原文件名 `Western_Blot标准操作.md`，**原稿正文一字不改**；
3. 创建同级整理版 `&Western_Blot标准操作.md` 并仅编辑它：
   - **大纲冻结**：你原有的标题文字、层级、顺序绝不被修改或删除；
   - **冒号槽位自动补全**：针对 `：` 后留白，结合上下文与检索补齐机制与解释（首次出现的术语按零基础解释规则写出「中文（英文全称，缩写）」）；
   - **局部不确定标注**：遇到受实验室体系影响的模糊参数，不在文末另起“待验证”章节，而是在原位标注为 `==具体高分子量蛋白（>200 kDa）的甲醇比例与延长时间需按实验室实测体系微调==（待确认：不同转膜缓冲液配方存在差异）`。
4. **此时停止**：不会把笔记自动复制到 `raw/`。

### 第 3 步：人类返修确认后触发 `note-approve`

你在 Obsidian 中审阅并修改 `&Western_Blot标准操作.md` 满意后，明确告知代理：“我接受这份整理版，请执行 `note-approve`”。代理会：

1. 保留原稿文件夹与 `&` 整理版不动；
2. 新建单篇 Raw 批次：`raw/unprocessed/note-approve/YYYY-MM-DD-HHmm-Western_Blot标准操作/Western_Blot标准操作.md`（文件名去掉 `&`）；
3. 仅在副本 frontmatter 增加流程字段：`processing_status: unprocessed`、`origin_note: "[[notes/method/Western_Blot标准操作/&Western_Blot标准操作]]"`、`note_approved_at: YYYY-MM-DD`；
4. 登记到 `raw/index.md` 与 `wiki/log.md` 后停止，等待后续统一 `ingest-raw`。

---

## 场景 2：网页剪藏 + Zotero 文献精读沉淀（`ingest-raw` → 人工复核 → `approve-ingest`）

### 第 1 步：区分「普通 Clip」与「重点 Clip（标题带 `*`）」

使用 Safari / 浏览器版 Obsidian Web Clipper 剪藏网页时，始终保存到 `raw/unprocessed/` 根目录（无需在保存时分类）。准备处理前：
- **普通 Clip**：标题不带 `*`。`ingest-raw` 只读本地 Markdown 本体，不展开正文超链接、不读附件，且在来源页注明“仅依据 Clip 本体提炼”。
- **重点 Clip**：如果你希望代理精读该篇并展开同单元 PDF、图片图版及补充材料，只需在 frontmatter `title`、一级标题或文件名（`.md` 前）末尾加上字面 `*`（例如 `示例论文-MAPK反馈调控*.md`）。如有多份相关剪藏或 PDF，可在 `raw/unprocessed/` 下新建一个临时批次文件夹放进同一组（建议每批 2–5 篇），或在 frontmatter 声明 `attachments: ["全文.pdf"]` / `ingest_group`。

### 第 2 步：在 Zotero 侧边栏发起「Ingest 待处理」

1. 在 Zotero 主文献库选中对应论文条目（此时侧边栏顶部 `contextChip` 显示该文献标题，也会统计 `未处理 N` 角标），点击快捷按钮 **「Ingest 待处理」**（`ingest_raw`）。
2. **先预报后写入**：代理先读取 `raw/index.md`、`wiki/index.md`、`wiki/log.md`，向你说明本次选中的单元、内容判断及拟更新页面。
3. **侧边栏工具审批卡片**：在默认 `review` 模式下：
   - 代理调用只读工具检索已有 Wiki，**自动放行**；
   - 代理首次写入 `wiki/sources/文献资料/...` 时，侧边栏弹出 **审批卡片**。如果确认本次工作正常，写入 `wiki/` 或 `notes/` 的 `.md` 文件可点击 **「本会话放行同类写操作」**，免去同一回合连续建多页时重复点击（但涉及 `raw/` 修改永远逐次确认）。
4. **重点文献的联动产出**：若当前单元被判定为重点 Clip 且属于文献，代理除了创建 `wiki/sources/` 证据页并更新 `wiki/literature-synthesis/` 或 `wiki/experimental-methods/` 外，还会在 `notes/article/论文正式题目/` 下同时创建：
   - **三栏共写笔记**（文件名与 Raw 完全一致，保留 `*`）：固定预置 `# 研究灵感`、`# 重点概念`、`# 实验技能` 三个一级标题，与你的随读想法并行共写；
   - **独立阅读报告**（`文献报告：论文正式题目.md`）：完整中文结构化精读报告（仅生成 Markdown，不自动导出 PDF）；
   - 并在 `wiki/sources/` 来源页正文与 frontmatter 互链。
5. **闸门停步**：全部完成后，代理将 Raw Markdown 的 `processing_status` 标为 `pending_review` 并更新 `raw/index.md`，随后停止工作，绝不擅自归档。

### 第 3 步：人工复核后执行「批准归档」

1. 你可以在侧边栏直接点击回答里的 `[[wiki/sources/...]]` 或 `[[notes/article/...]]` 双链，借助 `obsidian://open` 跳到 Obsidian 中检查：
   - 分类子目录是否准确（如有不能归入现有子目录的内容，代理会停下向你申请新增分类，绝不会擅自建“其他”目录）；
   - 实验读数的证据边界是否客观，是否如实记录了 `supports` / `contradicts`；
   - 重点文献的共写笔记和报告是否均已就位。
2. 确认无误后，在 Zotero 侧边栏点击 **「批准归档」**（`approve_ingest`），指定或确认要归档的 `pending_review` 单元。
3. 代理逐项核对来源页与索引，更新 `processing_status: processed`、`reviewed_at`、`processed_at`，将 Markdown 与关联 PDF/附件**整组迁入 `raw/processed/`**，并同步修复 `wiki/` 中所有残留的旧 `raw/unprocessed/` 路径链接与自检。

---

## 场景 3：Zotero 阅读现场追问与高价值回填（`query-wiki` → `inspool`）

1. **带着问题读新文献（`query-wiki`）**：
   - 在 Zotero 选中一篇新下载的论文（甚至在 PDF 中高亮一段话作为 `selected_text`），点击侧边栏 **「Vault 问答」**，输入：“结合我们库里已有的 Western Blot 和 Co-IP 实验记录，这篇文章图 2C 用 Co-IP 证明直接互作的结论严谨吗？”
   - 代理优先基于 `wiki/index.md`、`wiki/experimental-methods/` 与 `wiki/sources/` 回答（不会绕过 Wiki 去重新盲扫 `raw/`），并明确区分来源事实、综合判断与证据边界（例如指出 Co-IP 证明裂解物中共沉淀关联，但不能单独证明直接物理结合，仍需体外 Pull-down 佐证），附上 `[[sources/...#关键观点]]` 锚点。
2. **高价值结论回填（`inspool`）**：
   - 当这轮追问形成了一个值得长期保留的跨文献对比结论或排错经验，直接点击侧边栏 **「问题归档」**（`inspool`）。
   - 代理会将长版综合分析沉淀到最匹配的 `wiki/experimental-methods/` 或 `wiki/literature-synthesis/` 页面、更新 `supports`/`contradicts` 与 `wiki/log.md`；
   - 如果你在提示中明确指出了它对应哪一篇已 ingest 的重点文献，代理还会同时定位该文献在 `notes/article/论文正式题目/` 下的共写笔记，在 `# 实验技能`（或 `# 重点概念` / `# 研究灵感`）下自拟一个具体的 `##` 二级标题并追加一段凝练单点。

---

## 场景 4：周期巡检（`lint-wiki`）与跨学科定制提示

### 定期健康巡检（`lint-wiki`）

每隔一两周或积累了若干批次后，可在对话中输入“执行 `lint-wiki` 检查知识库健康状况”。代理会递归扫描 `wiki/` 与 `raw/`，输出按优先级排列的问题清单，检查：
- 孤立页面、缺少 `sources/` 支撑的强结论、直接用外部 URL 代替本地证据节点的页面；
- 批准归档后是否残留失效的 `raw/unprocessed/` 链接；
- 重点文献的 `notes/article/论文正式题目/` 是否缺同名共写笔记或 `文献报告：...md`；
- 是否存在长期积压的 `pending_review` 条目，或未成组归档的 Markdown/PDF。

对于断链或索引小偏差，代理只做低风险修复并记入 `wiki/log.md`；涉及结构迁移或内容判断的调整必须先向你汇报审批。

### 非生命科学用户的快速定制示例

如果你是**社会科学、法学、计算机或工程研究者**：
1. 在完成 `./scripts/init_vault.sh "<TARGET_VAULT_PATH>"` 初始化后，打开你个人 Vault 根目录的 `AGENTS.md`（切勿修改仓库源 `vault-template/`）。
2. 将「已批准的示范分类」替换为你的领域结构，例如将 `wiki/experimental-methods/` 改为存放 `定性访谈与田野方法/`、`计量因果推断/` 或 `系统评测与基线设计/`；
3. 将「面向零基础读者的解释规则」中的生信/湿实验术语样例替换为你所在领域的新手常见盲区（例如统计模型假设、法律要件或系统指标定义）；
4. 按 Vault 规则在 `wiki/meta/History/` 写一条变更记录并更新 `wiki/meta/History/index.md`，即可无痛复用整套 7 技能与 Zotero 侧边栏工作流。
