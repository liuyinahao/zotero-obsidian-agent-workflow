# 原始资料区说明

本目录用于存放未经代理改写的原始资料，以及少量流程性元数据。

## 目录结构

- `unprocessed/`：Web Clipper（如 Safari / 浏览器插件）新导入的待处理资料；保存时不分类
- `processed/`：经用户审阅并明确批准后归档的资料
- `assets/`：无法和 Markdown 同条目保存的图片、图版、补充 PDF 或数据文件（按文献来源建子目录）
- `index.md`：素材处理状态队列索引

## 使用建议

- 网页剪藏后先直接放入 `unprocessed/` 根目录。
- 若希望某篇网页资料在 ingest 时展开阅读其外链图片、PDF、数据与补充材料，请在剪藏标题（frontmatter `title`、一级标题或文件名）末尾添加字面 `*`；未带 `*` 的普通 Clip 默认只读取 Markdown 本体，不展开正文链接或附件。
- 用户明确接受已扩写并返修的课堂/方法笔记后，可由 `note-approve` 创建带 `origin_note` 的副本进入 `unprocessed/note-approve/`，随后与网页剪藏走同一套 ingest 流程。
- 原始资料尽量保留来源标题、原始链接、日期等上下文；只有用户确认没问题后，代理才可执行 `approve-ingest` 迁移到 `processed/`。

## 权限约定

本目录是事实来源层。除非用户明确要求，否则代理严禁改写这里的正文内容，仅允许以下流程性更新：

- 给 frontmatter 增加或更新 `processing_status`（`unprocessed` / `pending_review` / `processed`）
- 写入 `reviewed_at`、`processed_at`、`processed_into`
- 可选写入 `ingest_group` 与同目录关联附件列表 `attachments`
- 对 `note-approve` 副本写入 `origin_note` 与 `note_approved_at`
- 经批准后在 `unprocessed/` 与 `processed/` 之间成组迁移文件并更新 `index.md`

## 批量处理建议

Web Clipper 应始终先把新 clip 保存到 `unprocessed/` 根目录，无需在保存时手动分类。若多篇素材需要一起处理，推荐在开始 ingest 前任选以下一种方式：

- 在 `unprocessed/` 下新建一个临时批次子文件夹，把同批 Markdown、PDF 与附件放入其中
- 在这些 Markdown 的 frontmatter 中加上相同的 `ingest_group`

若 PDF 与网页 Markdown 不是同名文件，可在 Markdown frontmatter 中显式声明关联：

```yaml
attachments:
  - 全文.pdf
```
