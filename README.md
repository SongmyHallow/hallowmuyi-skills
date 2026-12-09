# hallowmuyi-skills

个人开发的 AI Agent Skills 仓库。每个技能一个目录，`SKILL.md` 为入口，其余资源按需加载。

## 技能列表

| 技能 | 说明 | 状态 |
|---|---|---|
| [`game-feature-teardown`](skills/game-feature-teardown/SKILL.md) | 游戏功能拆解：把单个功能拆成「本体 → 产品分布 → 设计目的 → 本土化魔改 → 方法论 → 证据」六段式暗色 HTML 报告，可同步飞书云文档 | 可用 |
| [`game-product-biography`](skills/game-product-biography/SKILL.md) | 游戏产品生平：七段式发展史（现状侧写 → 年表 → 关键节点 → 起伏曲线 → 兴衰解剖 → 可迁移教训 → 证据存疑），暗色 HTML + 飞书入库 | 可用 |
| [`game-knowledge-base`](skills/game-knowledge-base/SKILL.md) | 游戏知识库公告维护：抓原文 → 翻译结构化 → 六节体例飞书文档落 `01_版本更新` → 索引 Base 回写并维护时效链 | 可用 |
| [`hallowmuyi-game-library`](skills/hallowmuyi-game-library/SKILL.md) | 游戏知识库图书馆员：三层结构（台账 + 产品文件夹 + 资料索引）的建档、入库、卡片维护、检索作答、时效巡检与三方对账 | 可用 |
| [`hallowmuyi-blog`](skills/hallowmuyi-blog/SKILL.md) | 个人博客 hallowmuyi.space 维护：指定文本整理成文章发布；游戏书架新增条目、改评分/评价/外链/版本记录、调书架顺序与首页「近期游戏」 | 可用 |

## 目录约定

```
skills/<skill-name>/
├── SKILL.md          # 入口：触发条件、流程、自检
├── references/       # 按阶段读取的细则文档
└── scripts/          # 可执行脚本（Python）
```

## game-feature-teardown 使用

```bash
# 1. 生成六段式骨架
python3 skills/game-feature-teardown/scripts/scaffold_report.py \
  --game "王者万象棋" --feature "王中王" --competitors "王者荣耀" --out report.md

# 2. 填完正文后自检
python3 skills/game-feature-teardown/scripts/check_report.py report.md

# 3. 构建暗色 HTML（含侧边栏目录与暗/浅切换）
python3 skills/game-feature-teardown/scripts/build_html.py report.md \
  --title "《王者万象棋》「王中王」功能拆解" \
  --subtitle "一句话主线" --meta "自走棋;v1.7.1;2026-11-20;13 条证据" \
  --out report.html
```

## game-product-biography 使用

```bash
# 1. 自检七段结构、节点字段与证据链接
python3 skills/game-product-biography/scripts/check_biography.py bio.md

# 2. 构建暗色 HTML（侧栏锚定目录、图表、节点卡、暗/浅切换）
python3 skills/game-product-biography/scripts/build_biography.py bio.md \
  --title "《永劫无间》产品生平" --subtitle "2019—2026：三次台阶，两次退潮" \
  --meta "PC/Steam;2021.08—2026.11;31 条证据" --out bio.html

# 3. 转飞书可读版（图表换浅色图，节点/年表转原生块）
python3 skills/game-product-biography/scripts/to_lark_doc.py bio.md \
  --assets ./assets --out _feishu.md
```

## game-knowledge-base 使用

```bash
# 1. 公告 spec JSON（标题/meta/结论/关键改动/趋势/逐条中英对照）→ 飞书文档 XML
python3 skills/game-knowledge-base/scripts/build_announce_doc.py spec.json --out doc.xml

# 2. 自检（标题规范、中英成对、无空表、XML 合法、六节齐）
python3 skills/game-knowledge-base/scripts/check_announce_doc.py spec.json doc.xml

# 3. 落库（父 token 直接传 01_版本更新 文件夹）
lark-cli docs +create --doc-format xml --content "@./doc.xml" \
  --parent-token <01_版本更新 token> --as user --format json
```

索引回写、时效链与抓取坑见 `references/`（`ingest-workflow.md`、`doc-layout.md`、`index-base.md`、`lark-cli-pitfalls.md`）。

## hallowmuyi-game-library 使用

```bash
# 1. 三方对账（台账 / 产品文件夹 / 资料索引 Base），只读
python3 skills/hallowmuyi-game-library/scripts/audit_library.py --out audit.md

# 2. 台账 F 列旧租户超链接批量修复（默认只体检）
python3 skills/hallowmuyi-game-library/scripts/fix_catelog_links.py
python3 skills/hallowmuyi-game-library/scripts/fix_catelog_links.py --apply

# Windows 上 lark-cli 不在 PATH 时：
python skills/hallowmuyi-game-library/scripts/audit_library.py \
  --lark-cli "C:\...\lark-cli.exe" --out audit.md
```

技能不提供"一键入库"脚本：落位、写卡片、登记索引按 `SKILL.md` 的五步走，命令模板在 `references/ingest.md`，字段口径在 `references/architecture.md`，检索与作答在 `references/retrieve.md`。

## hallowmuyi-blog 使用

```bash
export BLOG_API_TOKEN=...        # 推荐；PowerShell: $env:BLOG_API_TOKEN="..."
# 没有 token 时改设 BLOG_ADMIN_PASSWORD，CLI 会登录后台换 7 天 cookie

# 文章：dry-run 校验 → 发布 → 读回
python3 skills/hallowmuyi-blog/scripts/blog_cli.py posts publish \
  --file article.md --slug my-article --tags "随笔,技术" --dry-run
python3 skills/hallowmuyi-blog/scripts/blog_cli.py posts publish \
  --file article.md --slug my-article --tags "随笔,技术"
python3 skills/hallowmuyi-blog/scripts/blog_cli.py posts get my-article

# 游戏：新增 → 改评分 → 加外链 → 放首页
python3 skills/hallowmuyi-blog/scripts/blog_cli.py games add \
  --slug hades --title "哈迪斯" --cover "https://.../hades.jpg" \
  --platforms "PC,Switch" --genres "动作,Roguelike"
python3 skills/hallowmuyi-blog/scripts/blog_cli.py games rate hades 8.7
python3 skills/hallowmuyi-blog/scripts/blog_cli.py games add-link hades \
  --title "评测" --url "https://..." --type article
python3 skills/hallowmuyi-blog/scripts/blog_cli.py layout add-featured hades
```

接口契约、正文口径、字段与常见坑见 `skills/hallowmuyi-blog/references/`。

## 本地安装与同步

技能仓库与运行环境各存一份，**两份必须同源**：

- 仓库 `skills/<name>/` 是唯一编辑源，不要直接改本机副本。
- 每次改完技能，按「改仓库 → 同步本机 → commit + push」一次做完，不要只改一处。
- 新增技能时同样要装到本机，否则不会被触发。

```powershell
# Windows：仓库 → 本机 .user_skills
Copy-Item -Recurse -Force skills\game-knowledge-base `
  "$env:LOCALAPPDATA\DoubaoWork\User Data\Profile 3\.doubaowork\agent_mode\workspace\.user_skills"

git add -A; git commit -m "..." ; git push
```

```bash
# macOS / Linux
cp -R skills/game-knowledge-base ~/.doubao/agent_mode/workspace/.user_skills/
```

## 维护

- 新增技能：新建 `skills/<name>/SKILL.md`，frontmatter 写 `name` 与 `description`。
- 改动一律走分支 + PR，不要直接改 `main`。
