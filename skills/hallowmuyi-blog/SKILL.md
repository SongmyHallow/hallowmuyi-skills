---
name: hallowmuyi-blog
description: 维护个人博客 hallowmuyi.space：把指定文本整理成文章发布（标题/日期/标签/描述/草稿），以及在游戏书架新增条目、按自然语言改评分/评价/封面/外链/版本记录/书架顺序和首页「近期游戏」。当用户说「发一篇博客」「把这段文字放到博客」「新游戏入库」「改一下某游戏的评分/外链」「把某游戏挪到书架前面」时使用。所有写操作走站点管理 API，不碰 D1/SQL。
---

# hallowmuyi.space · 个人博客维护

两条主线：

1. **文章**：把用户指定的文本（Markdown / 纯文本 / 草稿）整理成文章并发布。
2. **游戏书架**：新增游戏条目；用自然语言改评分、评价、封面、外链、版本记录、书架顺序。

内容存在 Cloudflare D1，页面请求时读库，**改完即时生效，没有构建/部署步骤**。所有写操作走 `scripts/blog_cli.py`，它封装了 `/api/*`、Bearer / 管理员 cookie 认证、乐观锁和 dry-run。

## 0. 先确认环境

```bash
# 二选一，优先 token：
export BLOG_API_TOKEN=...            # 与服务端 API_TOKEN 一致，至少 16 位（PowerShell: $env:BLOG_API_TOKEN="..."）
export BLOG_ADMIN_PASSWORD=...       # 没有 API_TOKEN 时：管理员密码，CLI 自动登录换 7 天 cookie

# 可选：默认 https://hallowmuyi.space
export BLOG_BASE_URL=https://hallowmuyi.space

# <skill-dir> = 本 SKILL.md 所在目录（运行时通常是 .user_skills/hallowmuyi-blog）
python <skill-dir>/scripts/blog_cli.py schema
python <skill-dir>/scripts/blog_cli.py games list
```

- 下文示例里的 `python .../blog_cli.py` 都指 `<skill-dir>/scripts/blog_cli.py`。

- 有 `BLOG_API_TOKEN` 时走 Bearer；没有时用 `BLOG_ADMIN_PASSWORD` 调 `/api/login`，拿到 `hm_admin` cookie 后复用，扩展性/权限与后台管理员一致。
- Windows 下设置用户环境变量即可，CLI 会直接读 `HKCU\Environment`，不必重启父进程。
- **不要把 token / 管理员密码打印到对话里**，也不要写进仓库文件。
- 本地联调可把 `BLOG_BASE_URL` 指向 `npm run dev` 的地址，token 用 `.dev.vars` 里的 `API_TOKEN`。

## 1. 发布文章

### 先读源文本

用户给文件路径就按路径读（`--file`）；给一段文字就用 `--text` 直接传。**不要凭标题补写正文，不要改事实、数字、链接**。需要润色时先问，或只做排版（标题层级、列表、空行）。

看目标文件长什么样：

- 已有 `---` frontmatter：`title` / `date` / `description` / `tags` / `slug` / `draft` 会被自动识别。
- 没有 frontmatter：开头一行 `# 标题` 会被当作标题并从正文移除。
- 正文保持 Markdown；站点用 marked（GFM + 换行即 `<br>`）渲染，没有代码高亮。
- **正文不要再带 H1**：页面模板自己渲染标题。`posts publish` 默认移除正文开头第一个 H1，`--keep-h1` 才保留。

### 定标题、slug、日期、标签、描述

| 字段 | 规则 |
|---|---|
| `title` | 必填。frontmatter 没有就用 H1 或 `--title` |
| `slug` | `^[a-z0-9][a-z0-9-]*$`；中文标题不会自动生成英文，必须显式 `--slug` |
| `date` | `YYYY-MM-DD`，默认北京时间今天 |
| `tags` | 逗号分隔，去重；保持用户原有标签用词 |
| `description` | 列表页/SEO 摘要；没给就从正文第一段自动提取，最多约 120 字 |
| `draft` | 默认按 frontmatter；`--draft` 存草稿（公开页不可见），`--publish` 明确发布 |

slug 用标题的英文意译或拼音，短、可读、不堆关键词；已有同主题文章时先 `posts list --q` 查一下，避免重复。

### 发布与确认

```bash
# 1. 先 dry-run 校验
python .../blog_cli.py posts publish --file article.md --slug my-article \
  --tags "随笔,技术" --dry-run

# 2. 正式发布
python .../blog_cli.py posts publish --file article.md --slug my-article \
  --tags "随笔,技术"

# 3. 读回来核对
python .../blog_cli.py posts get my-article
```

- 发布前 CLI 会查 slug 是否已存在；**已存在会拒绝新建**，不要为了绕过而换 slug 或 `--force`。要么换 slug，要么按用户意图走更新。
- 更新已有文章：`posts update <slug> --file patch.json`，patch 只放要改的字段；或先 `posts get <slug> --json` 看完整正文再决定。
- 删除：`posts delete <slug>`；**只有用户明确说删才做**，先 dry-run。
- 发布后把公开链接 `https://hallowmuyi.space/blog/<slug>/` 告诉用户。刚发布时边缘缓存最长 60 秒，管理员 cookie 不受影响。

细节（frontmatter、正文口径、常见错误）见 `references/post-publishing.md`。

## 2. 游戏书架

### 新增条目

至少需要：`slug`、`title`、`cover`（http/https 绝对地址）。推荐一并给平台、类型、开发商、发售日期、评分。

```bash
python .../blog_cli.py games add \
  --slug hades --title "哈迪斯" --cover "https://.../hades.jpg" \
  --platforms "PC,Switch" --genres "动作,Roguelike" \
  --developer "Supergiant Games" --release-date 2020-09-17 \
  --rating 8.7 --review "手感与叙事都顶。"
```

- **封面不许杜撰**：只接受用户给的 URL 或能确认的官方/商店图；拿不到就留空并问用户要，不要编一个不存在的地址。
- 封面按 3:4 竖版展示（`object-fit: cover`），Steam 的 `library_600x900` 接近但略窄，可接受。
- `addedAt` 默认今天（北京时间）；这是「加入书架」的日期，不是发售日。
- 草稿：`--draft`，公开页不可见，也不能进首页「近期游戏」。
- 新增前先 `games list --q 关键词` / `games get <slug>` 查重。

### 按自然语言编辑

先把用户的话落到具体字段，再选命令。**不要改用户没提的字段**。

| 用户说 | 命令 |
|---|---|
| 把评分改成 8.7 / 去掉评分 | `games rate <slug> 8.7` / `games rate <slug> clear` |
| 改我的评价 | `games review <slug> --text "..."`（长文用 `--file`） |
| 改封面 / 厂商 / 发售日 / 平台 / 类型 / 简介 | `games set <slug> --cover ... --developer ...` |
| 清空某个可选字段 | `games set <slug> --clear summary,official-url` |
| 加外链（文章/视频） | `games add-link <slug> --title "..." --url "..." --type article\|video [--note ...] [--date ...]` |
| 删外链 | `games remove-link <slug> --url "..."` 或 `--index N` |
| 加版本/更新记录 | `games add-timeline <slug> --version v1.2 --date 2026-11-30 --summary "..." [--url ...]` |
| 删版本记录 | `games remove-timeline <slug> --version v1.2` 或 `--index N` |
| 发布/转草稿 | `games set <slug> --publish` / `--draft` |

要点：

- 外链按 URL 去重：同一 URL 再加是**更新标题/类型/备注**，不会重复；数组字段整体读写，CLI 已带 `If-Match` 防止覆盖别人的修改。遇到 409 时外链/版本记录命令会停下，重跑一次即可。
- 版本记录按 `version` 去重，展示时按日期倒序。
- 评分 0–10、最多一位小数；「未评分」用 `clear`，不要写 0 分。
- 评价保留换行，页面按 pre-line 展示。
- **编辑任何字段都会把该游戏推到「最近更新」**（服务端把 `updatedAt` 写成今天），首页「近期游戏」顺序会变；这是预期行为，必要时告诉用户。
- 改完 `games get <slug>` 核对，并给出 `https://hallowmuyi.space/games/<slug>/`。

### 书架顺序与首页「近期游戏」

```bash
python .../blog_cli.py layout get
python .../blog_cli.py layout move hades --top            # 或 --bottom / --position 3 / --before X / --after Y
python .../blog_cli.py layout add-featured hades         # 最多 4 个，必须已发布
python .../blog_cli.py layout remove-featured hades
```

- `featured` 最多 4 个，必须是 `shelf` 里的、不能是草稿；空 `featured` 回退到「最近更新 4 个」。
- `layout get` 展示的是物化后的完整顺序（shelf 里没列出的游戏排在后面）。
- 调整顺序只在用户明确要求时做。

字段、校验、布局规则和更多例子见 `references/game-shelf.md`。

## 3. 硬规则

- **只走 API**：不要写 SQL、不要改 `src/lib/db.ts`、不要手工 curl；CLI 已处理认证、`If-Match`、`?dryRun=1`。
- **破坏性操作先 dry-run**：新建/更新/删除都加 `--dry-run` 看校验结果；删除必须用户明确同意。
- **不要 `--force`**：除非用户明确说「覆盖最新版本」。`--force` 跳过乐观锁，会静默覆盖别人的修改。
- **不要杜撰**：封面/官网/外链 URL、发售日期、开发商、评分、正文事实都必须有来源；不确定就问。
- **失败不要绕**：401 → 检查 `BLOG_API_TOKEN` 或 `BLOG_ADMIN_PASSWORD`；409 → 重读后重试；400 → 按错误信息修字段，不要换 slug 硬试。
- **不要改博客仓库源码**来发内容；内容只进 D1。需要改站点样式/接口时另开任务。
- 发布/编辑后用 `GET` 读回验证，再向用户汇报「已发布」；没执行的操作不要写成已完成。

## 4. 资源

- `scripts/blog_cli.py` — 唯一入口；`--help` 看全部命令。
- `references/api-contract.md` — 端点、认证、乐观锁、dry-run、错误码、请求/响应形状。
- `references/post-publishing.md` — frontmatter、正文口径、slug/日期/标签、发布与更新流程。
- `references/game-shelf.md` — 游戏字段、评分/外链/版本记录/布局、自然语言对照与坑。
