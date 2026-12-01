# API 契约（内容管理）

站点：`https://hallowmuyi.space`。所有 JSON 均为 UTF-8。

## 认证

首选脚本 token：

```
Authorization: Bearer <API_TOKEN>
```

- `API_TOKEN` 是 Worker secret；本地在 `.dev.vars` 的 `API_TOKEN`。
- 少于 16 位时服务端会忽略该 secret（等同于未配置），表现为 401。

没有 token 时可以用管理员密码换取 7 天 cookie：

```
POST /api/login
Content-Type: application/json

{ "password": "<ADMIN_PASSWORD>" }

→ 200 { "ok": true }
→ Set-Cookie: hm_admin=<exp>.<sig>; Path=/; HttpOnly; SameSite=Lax; Max-Age=604800
```

后续管理请求带 `Cookie: hm_admin=<exp>.<sig>`，服务端 `isAuthed` 同时接受 Bearer 和该 cookie。CLI 在 `BLOG_API_TOKEN` 为空、`BLOG_ADMIN_PASSWORD` 有值时自动登录；cookie 过期（7 天）或收到 401 时会重新登录一次。

- `/api/schema` 是公开端点，不需要认证。
- 只读的公开页面（`/blog/`、`/games/`）不需要 token，但本 skill 的 CLI 统一走管理 API 读回，便于拿到 `version`。

## 乐观锁

- 每个可写资源有一个毫秒级 ISO 字符串 `version`：
  - 文章：`posts.updated_at`
  - 游戏：`games.row_updated_at`
  - 游戏布局：`site_settings.updated_at`（key = `game_layout`）
- `GET` 单条返回 `{ <resource>: {...}, version: "..." }`；列表里每个游戏也带 `version`。
- `PUT` / `PATCH` / `DELETE` 带 `If-Match: <version>`。
- 版本不匹配 → `409 { "error": "...", "code": "conflict", "version": "<当前版本>" }`。
- 记录不存在 → `404`；`If-Match` 指向不存在的版本可能得到 `412`。
- 不带 `If-Match` 时服务端按「最后写入者赢」处理；CLI 默认会先 GET 再带上，只有 `--force` 才跳过。

## 试运行

两种等价写法，只校验、不落库（版本不变）：

- `?dryRun=1`
- 请求头 `X-Dry-Run: 1`

CLI 用 `--dry-run`。

## 文章

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/posts?q=<关键词>&full=1` | 列表；不带 `full` 只回 `name/slug/title/version`（不含 date/body） |
| `GET` | `/api/posts/<slug>` | `{ post, version }`，`post` 含 `body` |
| `POST` | `/api/posts` | `{ slug, post }`；slug 已存在 → 400 |
| `PATCH` | `/api/posts/<slug>` | `{ post: { 只放要改的字段 } }`；合并语义 |
| `DELETE` | `/api/posts/<slug>` | 删除 |

`post` 字段：

```json
{
  "title": "标题",
  "date": "2026-11-30",
  "description": "列表摘要",
  "tags": ["随笔", "技术"],
  "draft": false,
  "body": "Markdown 正文"
}
```

- `title`、`body` 必填；`date` 必须是真实存在的 `YYYY-MM-DD`；`tags` 去重。
- `body` 是 Markdown，页面用 marked（GFM + `breaks: true`）渲染，不包含 frontmatter。
- 页面模板自己渲染标题，正文不需要 H1。

## 游戏

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/games?q=<关键词>` | `{ games: [ { ...game, version } ] }` |
| `GET` | `/api/games/<slug>` | `{ game, version }` |
| `POST` | `/api/games` | `{ slug, game }`；slug 已存在 → 400 |
| `PATCH` | `/api/games/<slug>` | `{ game: { 只放要改的字段 } }`；合并语义 |
| `DELETE` | `/api/games/<slug>` | 删除 |

`game` 字段（驼峰，API 层）：

```json
{
  "title": "哈迪斯",
  "originalTitle": "Hades",
  "cover": "https://.../cover.jpg",
  "summary": "一句话简介",
  "developer": "Supergiant Games",
  "publisher": "Supergiant Games",
  "releaseDate": "2020-09-17",
  "addedAt": "2026-11-30",
  "officialUrl": "https://...",
  "platforms": ["PC", "Switch"],
  "genres": ["动作", "Roguelike"],
  "scores": [{"source": "IGN", "score": "9/10"}],
  "relatedPosts": ["some-post-slug"],
  "links": [{"title": "评测", "url": "https://...", "type": "article", "note": "9/10", "date": "2026-11-30"}],
  "timeline": [{"version": "v1.0", "date": "2020-09-17", "summary": "首发", "url": "https://..."}],
  "rating": 8.7,
  "myReview": "多行评价\n保留换行",
  "draft": false
}
```

- 必填：`title`、`cover`、`addedAt`。
- `PATCH` 是浅合并：只传要改的字段。数组字段（`platforms` / `genres` / `scores` / `relatedPosts` / `links` / `timeline`）**整体替换**，读改写时务必带上读到的 `version`。
- 可选字段传 `null` 即清空（`rating`、`myReview`、`summary`、`developer`、`releaseDate`、`officialUrl` 等）。CLI 的 `--clear` 就是发 `null`。
- 服务端会把 `updatedAt` 写成北京时间当天；因此**任何编辑都会把该游戏推到「最近更新」**，影响首页「近期游戏」顺序。
- 校验（`src/lib/validate.ts`）：
  - slug：`^[a-z0-9][a-z0-9-]*$`
  - 日期：`^\d{4}-\d{2}-\d{2}$` 且真实存在
  - URL：仅 `http` / `https` 绝对地址
  - `rating`：0–10，最多一位小数；`null` = 未评分
  - `links[].type`：`article` | `video`
  - `relatedPosts`：文章 slug

## 游戏布局

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/game-layout` | `{ layout: { shelf, featured }, version }` |
| `PUT` | `/api/game-layout` | `{ layout: { shelf, featured } }`，带 `If-Match` |

- `shelf`：书架顺序。可以只列一部分，未列出的游戏按「最近更新」排在后面。CLI 的 `layout move` 会先物化成完整列表再 PUT。
- `featured`：首页「近期游戏」，最多 4 个；必须来自 `shelf`，不能是草稿。空数组回退到「最近更新 4 个」。
- 布局写入同样支持 `?dryRun=1` 和 `If-Match`。

## 错误码速查

| 状态 | 含义 | 处理 |
|---|---|---|
| 400 | 字段校验失败 / slug 已存在 | 按返回的 `error` 修字段；slug 换一个或改走更新 |
| 401 | token 缺失/错误，或管理员密码错误 | 检查 `BLOG_API_TOKEN`（≥16 位）或 `BLOG_ADMIN_PASSWORD` |
| 404 | 记录不存在 | 先 `list` / `get` 确认 slug |
| 409 | 版本冲突 | CLI 自动重读重试一次；数组字段（外链/版本记录）会停止并提示重跑，避免用旧数组覆盖 |
| 412 | `If-Match` 无效/记录已删 | 重新 GET |

## 缓存

- 公开 HTML 走 Workers Cache API，60 秒；带 `hm_admin` cookie 的请求绕过缓存。
- 内容写入后不需要构建；刷新页面即可看到，最长等 60 秒（普通访客）。
