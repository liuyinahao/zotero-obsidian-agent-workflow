---
name: lint-wiki
description: 检查 Wiki 的证据链、链接、索引与 Raw 队列及子文件夹批次状态，并仅修复低风险问题。
---

# lint-wiki

读取 `AGENTS.md`、`wiki/index.md`、`raw/index.md` 和 `wiki/log.md`，递归检查 `wiki/literature-synthesis/`、`wiki/experimental-methods/`、`wiki/research-directions/` 与 `wiki/sources/`。

检查孤立页、缺少来源支撑的强结论、未标注推断、失效链接、重复页、索引或流程状态不一致、关联 Markdown/PDF 未成组处理，以及批准后遗留的 `raw/unprocessed/` 链接。对新流程 ingest 的重点文献，核对 `notes/article/论文正式题目/` 下是否同时存在与 Raw 同名的共写笔记及 `文献报告：论文正式题目.md`，并核对来源页回链；旧流程留下的根目录文件不因位置而误报或自动迁移。Web Clipper（如 Safari 版）新保存的 clip 应位于 `raw/unprocessed/` 根目录；为 ingest 新建的子文件夹是合法批次，不得误报。新知识页面只能位于三个活动主题目录。

先输出按优先级排序的问题清单；只修复低风险的链接或索引问题，并将结果写入 `wiki/log.md`。涉及未经当前会话明确授权的内容判断、目录结构或原始资料迁移时，先报告并等待用户决定。

同时检查页面是否落在 `AGENTS.md` 已批准分类中；来源页与三个知识目录都递归扫描。发现难以归类或需要新增分类时先提出名称、理由和页面范围，取得用户明确同意后再建目录，不以“其他”或临时目录代替审批。保留用户的合法分类调整。
