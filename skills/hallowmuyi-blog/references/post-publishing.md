# 文章发布细则

## 1. 输入

- 用户给的是**文件路径**：直接读文件，保留原有段落和链接，用 `--file`。
- 用户给的是**一段文字**：用 `--text` 直接传入（短内容），或先存成临时 `.md` 再 `--file`；不要凭空扩写。
- 用户只给标题/主题：先要正文或提纲；没有正文不要发布空文章。

可以做的整理：统一标题层级、补空行、把裸 URL 改成 Markdown 链接、修正明显的错别字——但**不改事实、数字、日期、人名、引语**。

## 2. frontmatter

`posts publish` 支持简单的 YAML frontmatter（在文件开头）：

```markdown
---
title: 标题
date: 2026-11-30
description: 列表页摘要
tags: [随笔, 技术]
slug: my-article
draft: false
---

正文……
```

- 支持的键：`title` / `date` / `description` / `tags` / `slug` / `draft`。
- `tags` 支持 `[a, b]` 或逐行 `- a`。
- 未知键会被忽略。
- frontmatter 不会进入正文。
- 没有 frontmatter 也完全可以，靠命令行参数和 H1。

## 3. 正文口径

- **不要写 H1**。页面模板已经渲染标题；`posts publish` 默认移除正文第一个 `# 标题`，只有 `--keep-h1` 才保留（通常不要用）。
- 小节从 `##` 开始。
- Markdown 由 marked 渲染：GFM 表格、任务列表、删除线可用；**没有代码高亮**，代码块会以普通 `<pre>` 呈现。
- `breaks: true`：正文里的单个换行会变成 `<br>`。写诗/短句没问题；长段落不要手动硬换行，否则每行都会断。
- 图片用 `![alt](https://...)`，只使用用户给的或已确认存在的地址。
- 站内链接用相对路径或完整域名均可，例如 `/blog/another-post/`、`/games/hades/`。

## 4. 字段决策

### 标题

优先级：`--title` > frontmatter `title` > 正文 H1 > 报错。

### slug

优先级：`--slug` > frontmatter `slug` > 从英文标题推导。

- 规则：`^[a-z0-9][a-z0-9-]*$`，建议 3–5 个词。
- 中文标题推导结果为空，**必须显式给 `--slug`**（英文意译或拼音）。
- 发布前 CLI 会 `GET /api/posts/<slug>` 查重；已存在直接拒绝，不会覆盖。

### 日期

- 优先级：`--date` > frontmatter `date` > 北京时间今天。
- 格式 `YYYY-MM-DD`，必须是真实存在的日期。

### 标签

- 优先级：`--tags` > frontmatter `tags`。
- 逗号（中英文均可）分隔，自动去重、去掉开头的 `#`。
- 尽量复用已有标签：`posts tags` 看现有标签和数量。

### 描述

- 优先级：`--description` > frontmatter `description` > 自动提取。
- 自动提取取正文第一段非标题/列表/引用/代码的文本，压缩空白，超过约 120 字截断加 `…`。
- 描述会出现在首页列表和页面 meta 描述里，写一句能独立成立的话，不要用「本文介绍了……」开头。

### 草稿

- `--draft` 强制草稿；`--publish` 强制发布；都不给时看 frontmatter `draft`（默认 false）。
- 草稿不会出现在公开列表。游戏 `relatedPosts` 可以写草稿 slug，但读者点不到；发布前确认。

## 5. 发布

```bash
# 校验
python .../blog_cli.py posts publish --file article.md --slug my-article \
  --tags "随笔,技术" --dry-run

# 发布
python .../blog_cli.py posts publish --file article.md --slug my-article \
  --tags "随笔,技术"

# 核对
python .../blog_cli.py posts get my-article
```

成功后输出公开链接：`https://hallowmuyi.space/blog/<slug>/`。

## 6. 更新已有文章

CLI 没有「用整个文件覆盖」的快捷命令，避免误伤。流程：

```bash
# 1. 读完整文章和 version
python .../blog_cli.py posts get my-article --json > article.json

# 2. 只写要改的字段到 patch.json
#    { "body": "新正文……", "tags": ["随笔"] }

# 3. 局部更新（CLI 自动带 If-Match）
python .../blog_cli.py posts update my-article --file patch.json
```

- `PATCH` 是合并：没传的字段保持原样。
- 如果只是改正文，patch 里只放 `body`，不要重发 `title/date`。
- 409 表示有人先改了；重新 `get` 后再改。

## 7. 删除

```bash
python .../blog_cli.py posts delete my-article --dry-run
python .../blog_cli.py posts delete my-article
```

只有用户明确说「删掉」才执行；删除后不可恢复。若文章被游戏的 `relatedPosts` 引用，记得提醒用户或顺手清理。

## 8. 常见错误

| 报错 | 原因 | 处理 |
|---|---|---|
| `slug「x」已存在，未发布` | slug 冲突 | 换 slug；或确认要更新后走 `posts update` |
| `无法从中文标题自动生成 slug` | 标题纯中文且没给 `--slug` | 给英文/拼音 slug |
| `正文为空` | 文件只有 frontmatter/H1 | 检查源文件 |
| `日期格式应为 YYYY-MM-DD` | 日期写错 | 修正 |
| `认证失败（401）` | token 错/短，或管理员密码错 | 检查 `BLOG_API_TOKEN` 或 `BLOG_ADMIN_PASSWORD` |
| `接口错误（400）` | 字段校验失败 | 看返回的 `error`，通常是 title/body/date |
