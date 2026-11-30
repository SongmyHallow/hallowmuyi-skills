# hallowmuyi-skills

个人开发的 AI Agent Skills 仓库。每个技能一个目录，`SKILL.md` 为入口，其余资源按需加载。

## 技能列表

| 技能 | 说明 | 状态 |
|---|---|---|
| [`game-feature-teardown`](skills/game-feature-teardown/SKILL.md) | 游戏功能拆解：把单个功能拆成「本体 → 产品分布 → 设计目的 → 本土化魔改 → 方法论 → 证据」六段式暗色 HTML 报告，可同步飞书云文档 | 可用 |
| [`game-knowledge-base`](skills/game-knowledge-base/SKILL.md) | 游戏知识库公告维护：抓原文 → 翻译结构化 → 六节体例飞书文档落 `01_版本更新` → 索引 Base 回写并维护时效链 | 可用 |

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
