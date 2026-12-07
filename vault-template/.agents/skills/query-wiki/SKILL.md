---
name: query-wiki
description: 基于现有 Wiki 回答问题，优先本地来源证据，并按文献综合、实验技能和研究方向组织回填建议。
---

# query-wiki

读取 `AGENTS.md` 和 `wiki/index.md`，优先检索 `wiki/literature-synthesis/`、`wiki/experimental-methods/`、`wiki/research-directions/` 及必要的 `wiki/sources/`。

- 基于已有 Wiki 回答，不应绕过 Wiki 回到 `raw/` 进行一次性总结。
- 关键判断链接到本地来源页或具体小节；清楚区分来源事实、当前综合判断和待验证问题。
- 若结果值得长期保留，建议回填到最匹配的主题目录。
