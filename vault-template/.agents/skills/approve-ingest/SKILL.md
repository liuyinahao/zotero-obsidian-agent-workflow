---
name: approve-ingest
description: 在用户明确确认后，归档 pending_review 的网页资料及其关联 PDF/附件，并修复本地 raw 引用。
---

# approve-ingest

仅在用户明确批准某个 `pending_review` ingest 单元后使用。

1. 读取 `AGENTS.md`、`raw/index.md` 与 `wiki/log.md`，在 `raw/unprocessed/` 中定位被批准的 Markdown 原始资料或子文件夹批次。
2. 找到其同名 PDF，或由 `attachments` / `ingest_group` 关联的附件；必须与 Markdown 作为同一单元归档。
3. 核对对应来源页、`processed_into` 和索引记录是否存在；不一致时先报告，不要迁移。
4. 更新 Markdown 的 `processing_status: processed`、`reviewed_at` 和 `processed_at`，不得修改 PDF。
5. 若 ingest 单元位于子文件夹中，先检查 `raw/processed/` 下同名批次目录是否存在；无冲突时将整个批次目录迁入并保留结构。若 ingest 单元位于 `raw/unprocessed/` 根目录，则检查各目标文件路径是否冲突后迁入。发生任何冲突时报告并停止，不得自动重命名或覆盖；迁移后修复所有指向旧 `raw/unprocessed/` 的本地链接。
6. 更新索引和日志，并报告归档文件与残留路径检查结果。

不得大幅改写 Wiki 正文，也不得改变文件夹结构。
