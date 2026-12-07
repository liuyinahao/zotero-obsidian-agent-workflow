---
name: note-approve
description: 在用户明确接受已扩写并返修的 notes/class 或 notes/method 笔记后，创建可追溯副本并送入 Raw ingest 队列。
---

# note-approve

仅在用户明确表示接受某一份已由 `expand-notes` 整理、且已由用户检查或返修的笔记时使用。

1. 读取根目录 `AGENTS.md`、用户指定的 `&` 前缀整理版、同目录无前缀原始版本、`raw/index.md` 与 `wiki/log.md`。确认该笔记位于 `notes/class/` 或 `notes/method/`，原始版与整理版成对存在，且本次用户表达的是明确接受，而不是要求继续修改或仅查看。
2. 保留原始版、整理版及其文件夹结构不动。以已接受的 `&` 前缀整理版为准，创建一个单篇 Raw 批次：`raw/unprocessed/note-approve/YYYY-MM-DD-HHmm-原笔记名/原笔记名.md`；批次和副本均使用去掉 `&` 的原笔记名。写入前检查目标目录和文件均不存在；若冲突则报告并停止，不得自动重命名或覆盖。
3. 副本保留整理版正文与既有 frontmatter；仅在副本 frontmatter 中加入或更新流程元数据：`processing_status: unprocessed`、`origin_note`（整理版的本地 wiki 链接）和 `note_approved_at`。整理版没有 frontmatter 时，在副本正文之前新增该元数据块。不得在副本中重新扩写、删改或重排笔记内容。
4. 在 `raw/index.md` 将该副本登记为未处理素材，标明其为 `note-approve` 副本及 `origin_note`；在 `wiki/log.md` 追加 `note-approve` 日志。此时不得创建来源页、主题页或任何 `pending_review` 状态。
5. 完成后停止，不自动运行 `ingest-raw`。后续用户要求 ingest 时，该副本与网页剪藏素材使用同一套 `unprocessed → pending_review → processed` 流程；来源页必须回链原笔记。
