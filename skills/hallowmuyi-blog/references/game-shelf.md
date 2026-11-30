# 游戏书架细则

## 1. 字段

| 字段 | API 名 | 必填 | 说明 |
|---|---|---|---|
| slug | `slug` | ✅ | 小写字母/数字/连字符；创建后**不可改**（PATCH 会保留原 slug） |
| 标题 | `title` | ✅ | 中文名优先 |
| 原名 | `originalTitle` | | 英文/日文原名 |
| 封面 | `cover` | ✅ | http/https 绝对地址；3:4 竖版最佳 |
| 简介 | `summary` | | 一两句话 |
| 开发商 | `developer` | | |
| 发行商 | `publisher` | | |
| 发售日期 | `releaseDate` | | `YYYY-MM-DD` |
| 加入日期 | `addedAt` | ✅ | `YYYY-MM-DD`，默认今天（北京时间） |
| 官网 | `officialUrl` | | http/https |
| 平台 | `platforms` | | 字符串数组，如 `["PC","Switch"]` |
| 类型 | `genres` | | 字符串数组，如 `["动作","Roguelike"]` |
| 媒体评分 | `scores` | | `[{"source":"IGN","score":"9/10"}]`，`score` 是字符串 |
| 关联文章 | `relatedPosts` | | 文章 slug 数组 |
| 外链 | `links` | | `[{"title","url","type","note?","date?"}]` |
| 版本记录 | `timeline` | | `[{"version","date","summary","url?"}]` |
| 我的评分 | `rating` | | 0–10，最多一位小数；`null` = 未评分 |
| 我的评价 | `myReview` | | 多行文本，保留换行 |
| 草稿 | `draft` | | 草稿不进公开列表、不能进首页 |

## 2. 新增

```bash
python .../blog_cli.py games add \
  --slug hades \
  --title "哈迪斯" \
  --cover "https://.../hades.jpg" \
  --original-title "Hades" \
  --platforms "PC,Switch" \
  --genres "动作,Roguelike" \
  --developer "Supergiant Games" \
  --publisher "Supergiant Games" \
  --release-date 2020-09-17 \
  --official-url "https://www.supergiantgames.com/games/hades/" \
  --scores "IGN=9/10,Metacritic=93" \
  --rating 8.7 \
  --review "手感、叙事、音乐都在线。" \
  --related-posts hades-review
```

- 先用 `games list --q 关键词` 和 `games get <slug>` 查重。
- 封面拿不到就**问用户**，不要编 URL；拿不准比例就选 3:4 或 Steam `library_600x900`。
- `--scores` 的格式是 `来源=分数`，多个用逗号分隔；分数原样保留（`9/10`、`93`、`特别好评`）。
- 新条目默认已发布；想先藏着用 `--draft`。

## 3. 编辑

### 评分

```bash
python .../blog_cli.py games rate hades 8.7    # 0–10，一位小数
python .../blog_cli.py games rate hades clear  # 变回未评分
```

- 页面按 `toFixed(1)` 展示，所以 8.7 显示 `8.7`，9 显示 `9.0`。
- 「未评分」≠ 0 分；不要用 0 代替。

### 评价

```bash
python .../blog_cli.py games review hades --text "第一行
第二行"
python .../blog_cli.py games review hades --file review.md
python .../blog_cli.py games review hades --clear
```

- 原文保留，不做「润色」除非用户要求；换行会保留。
- 长文先写文件再 `--file`，避免 shell 转义问题。

### 标量字段

```bash
python .../blog_cli.py games set hades --cover "https://.../new.jpg"
python .../blog_cli.py games set hades --developer "Supergiant Games" --publisher "Private Division"
python .../blog_cli.py games set hades --release-date 2020-09-17
python .../blog_cli.py games set hades --platforms "PC,PS5,Switch" --genres "动作,Roguelike"
python .../blog_cli.py games set hades --summary "一句话简介"
python .../blog_cli.py games set hades --official-url "https://..."
python .../blog_cli.py games set hades --scores "IGN=9/10"
python .../blog_cli.py games set hades --related-posts hades-review,another-post
```

清空可选字段（发 `null`）：

```bash
python .../blog_cli.py games set hades --clear summary,official-url,rating
```

可清空：`originalTitle`、`summary`、`developer`、`publisher`、`releaseDate`、`officialUrl`、`platforms`、`genres`、`relatedPosts`、`rating`、`myReview`。`title`/`cover`/`addedAt` 不能清空。

### 外链

```bash
# 新增（文章或视频）
python .../blog_cli.py games add-link hades \
  --title "IGN 评测" --url "https://www.ign.com/articles/hades-review" \
  --type article --note "9/10" --date 2020-09-17

# 同一 URL 再加 = 更新标题/类型/备注，不会重复
python .../blog_cli.py games add-link hades \
  --title "IGN 评测（视频版）" --url "https://www.ign.com/articles/hades-review" --type video

# 删除
python .../blog_cli.py games remove-link hades --url "https://..."
python .../blog_cli.py games remove-link hades --index 2
```

- URL 必须 http/https；按去掉末尾 `/` 后比较去重。
- `--type` 只能是 `article` / `video`；页面会显示对应标签。
- `--note` 是短备注（评分、作者、发布时间都行）；`--date` 是链接日期。

### 版本记录

```bash
python .../blog_cli.py games add-timeline hades \
  --version "v1.0" --date 2020-09-17 --summary "首发"
python .../blog_cli.py games add-timeline hades \
  --version "v1.1" --date 2021-08-15 --summary "大型更新：新增结局" \
  --url "https://.../patch-notes"
python .../blog_cli.py games remove-timeline hades --version v1.1
python .../blog_cli.py games remove-timeline hades --index 1
```

- 按 `version` 去重：同一版本号再加是更新。
- 展示按日期倒序；CLI 写入时已排序。
- `summary` 必填；`url` 可选。

## 4. 书架与首页

```bash
python .../blog_cli.py layout get
python .../blog_cli.py layout move hades --top
python .../blog_cli.py layout move hades --bottom
python .../blog_cli.py layout move hades --position 3
python .../blog_cli.py layout move hades --before celeste
python .../blog_cli.py layout move hades --after celeste
python .../blog_cli.py layout add-featured hades
python .../blog_cli.py layout remove-featured hades
```

- `shelf` 是书架顺序；可以只列一部分，没列出的按最近更新排后面。CLI 的 `move` 会物化完整 shelf。
- `featured` 是首页「近期游戏」：最多 4 个、必须来自 shelf、不能是草稿。空值回退到「最近更新 4 个」。
- 用户说「放到书架最前面」= `move --top`；「首页也放上」= `add-featured`。两者不同，别混。

## 5. 自然语言对照

| 用户说 | 落点 |
|---|---|
| 新加一个游戏《X》 | `games add`；缺封面/slug 先问 |
| 把《X》评分改成 9 分 | `games rate <slug> 9.0` |
| 给它打 8.5，评语写…… | `games rate` + `games review` |
| 评价改一下，写成…… | `games review --text` |
| 封面换掉 | `games set --cover`；没 URL 就问 |
| 加个评测链接 | `games add-link --type article` |
| 加个 B 站视频 | `games add-link --type video` |
| 把那个链接删了 | `games remove-link --url/--index`；不确定哪条就先 `games get` |
| 记录一下 1.2 更新 | `games add-timeline` |
| 挪到书架第一个 | `layout move --top` |
| 首页也显示 | `layout add-featured` |
| 从首页撤下 | `layout remove-featured` |
| 先别公开 | `games set --draft` / 新建 `--draft` |

## 6. 坑

- **任何编辑都会更新 `updatedAt`**，把游戏推到首页「最近更新」。用户没要求时不要顺手改字段。
- **数组字段是整体替换**：`platforms`、`genres`、`links`、`timeline` 等。手写 JSON patch 时先 GET 再改；CLI 已处理并带 `If-Match`。
- **slug 不可改**：PATCH 会强制保留原 slug。要换 slug 只能删了重建，旧链接会 404；先跟用户确认。
- **封面比例**：页面按 3:4 裁切，选竖版；横版图会被裁掉两侧。
- **评分为 null 才是未评分**，0 是 0 分。
- **`scores` 的 score 是字符串**，`9/10` 可以，别写成数字 9。
- **`relatedPosts` 写文章 slug**，不是标题；写错会产生死链。
- **草稿不能进 featured**；草稿可以留在 shelf 里。
- **删除游戏不可恢复**，且可能让 `shelf/featured` 留下悬空 slug；删除前确认，删后跑 `layout get` 检查。
