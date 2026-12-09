# 建档与入库

写入前一律先读：目标文档 `docs +fetch`、目标目录 `drive files list`。同名已在库就报 token，不重建。

## 第 0 步：先分类

| 问题 | 结论 |
|---|---|
| 这个产品在台账里吗？ | 查 A 列；没有就先加行、建文件夹 |
| 生命周期类型？ | 资料是否随时间增长 → `长线运营` / `首发型`（拿不准按长线） |
| 产品重要性？ | `关键产品` → A/B 型完整结构；`非关键产品` → 只放速览卡 |
| 这份资料是什么类型？ | 版本更新 / 赛季更新 / 数据 / 素材 / 分析 / 功能参考 → 决定子目录 |
| 这份资料已入库吗？ | 按标题在目标目录里查重 |

## 第 1 步：定位与查重

```powershell
lark-cli drive +search --query "产品名或文档标题" --as user --format json
```

- 标题在 `result_meta.title_highlighted`（含 `<h>` 高亮标签，正则去掉再比对），token 在 `result_meta`。
- 同名的会有好几份：只认 `my.feishu.cn` 且在 `game-library`（`GjwufECr6liKovdREUScqoIR6xf`）下的那份。
- 列目录（PowerShell 必须走 `@文件`，直接用 JSON 引号会被吞）：

```powershell
lark-cli drive files list --params "@C:\Users\<你>\AppData\Local\Temp\p.json" --as user --format json
# p.json: {"folder_token":"<目录token>","page_size":200}
```

`has_more=true` 就拿 `next_page_token` 继续，别只看第一页。

## 第 2 步：新产品建档（顺序不能反）

1. **建产品文件夹**（父目录固定为 `GjwufECr6liKovdREUScqoIR6xf`）：

```powershell
lark-cli drive +create-folder --folder-token GjwufECr6liKovdREUScqoIR6xf --name "【主类型/补充类型】游戏名" --as user --format json
```

2. **建子目录**：长线 `01_版本更新` `02_数据报告` `03_素材与参考` `04_分析沉淀`；首发 `01_版本与DLC` `02_表现与口碑` `03_分析与拆解`。用同一个 `+create-folder`，父 token 换成新产品文件夹。非关键产品跳过这一步。
3. **建卡**：`docs +create` 到产品文件夹根（`--parent-token` 传产品文件夹 token），标题 `产品 · 产品现状卡` / `产品 · 首发卡` / `产品 · 速览卡`，正文按 `architecture.md` 的栏目。没素材的栏目写「待补」，别编。
4. **台账加行**：当前数据到第 251 行，新行从 A252 开始：

```powershell
lark-cli sheets +csv-put --spreadsheet-token NveHs6lBSh06ojtQqijceQGq6mh --sheet-name Sheet1 `
  --start-cell A252 --csv "@C:\Users\<你>\AppData\Local\Temp\row.csv" --as user
```

`row.csv` 一行 10 列：游戏名、平台、主类型、补充类型、开发商、`点击跳转`（占位）、发售日期、状态、生命周期类型、产品重要性。含逗号的字段按 RFC4180 加引号。
5. **回填 F 列超链接**（覆盖刚才的占位文本）：

```powershell
lark-cli sheets +cells-set --spreadsheet-token NveHs6lBSh06ojtQqijceQGq6mh --sheet-name Sheet1 `
  --range "F252:F252" --cells '@C:\Users\<你>\AppData\Local\Temp\f.json' --as user
```

```json
[[{"rich_text":[{"type":"link","text":"点击跳转","link":"https://my.feishu.cn/drive/folder/<产品文件夹token>"}]}]]
```

链接域名只能是 `my.feishu.cn`。历史上整列出过 248 条指向旧租户 `scnomydbegql.feishu.cn` 的错链，已用 `scripts/fix_catelog_links.py` 批量修好；新行别再把旧地址复制进来。

6. **给索引「产品」字段加选项**：

```powershell
lark-cli base +manage-select-options --base-token L2K8bXfAcaESMUsQFU3cCFuX6bh `
  --table-id tbl0W4XEZqTv4QEG --field-id "产品" `
  --json '{"operations":[{"operation":"add","name":"产品名"}]}' --as user
```
7. **交付前回查**：目录里能看到文件夹与卡、台账最后一行字段齐、Base 的「产品」有新选项。

## 第 3 步：新资料落位

1. 命名：`[产品]_类型_标识_YYYYMMDD`，日期用资料本身的日期。
2. 建文档：`docs +create --doc-format xml --content "@./doc.xml" --parent-token <子目录 token> --as user`；纯段落可用 `--doc-format markdown`。正文需要表格、callout 时写 XML，结构照同产品最新一篇。
3. 建完 `docs +fetch` 读回标题与首段，确认落到对的父目录、标题没被截断。
4. **公告类不要在这里重写**：抓取翻译六节体例是 `game-knowledge-base` 的活。它建好文档后，回来做第 4、5 步即可。

## 第 4 步：索引登记

```powershell
lark-cli base +record-batch-create --base-token L2K8bXfAcaESMUsQFU3cCFuX6bh `
  --table-id tbl0W4XEZqTv4QEG --json "@C:\Users\<你>\AppData\Local\Temp\rec.json" --as user
```

```json
{"create_records":[{
  "资料标题":"[Deadlock]_版本更新_Minor Update 11-30-2026_20261130",
  "版本号":"Minor Update - 11-30-2026",
  "产品":["Deadlock"],
  "资料类型":["版本更新"],
  "来源等级":["官方公告"],
  "主题标签":["英雄与平衡","战斗与系统"],
  "发布日期":"2026-11-30 10:00:00",
  "时效状态":["历史"],
  "失效条件":"已被 Minor Update 11-29-2026（2026-11-29）覆盖",
  "一句话结论":"七名英雄数值微调，Haze 与 Wraith 技能冷却上调，装备价格整体下调 4%",
  "原链接":"[https://my.feishu.cn/docx/xxx](https://my.feishu.cn/docx/xxx)",
  "录入人":[{"id":"ou_e658cbd29bcb252df9460ab694f538cc","name":"不弯的香蕉"}]
}]}
```

- select 字段一律传数组；`主题标签` 多个也放在同一个数组里，不要拼逗号。
- 新产品先加选项（第 2 步第 6 小步），否则写入会失败或落空。
- 补录旧版本时不要抢 `现行`，一律 `历史` + "已被紧随其后那一版覆盖"。

## 第 5 步：回写上层

| 产品形态 | 改哪 | 改什么 |
|---|---|---|
| 长线 | 产品现状卡 → 当前版本与运营状态 | 当前版本号、上线日期、最近一次热修；同步在「变更记录」加一行 |
| 首发 | 首发卡 → 首发表现 | 媒体均分/好评率/销量等，必须带来源与日期；没来源留「待补」 |
| 非关键 | 速览卡 | 只在该产品有实质变化时改「一句话判断」 |

用 `docs +fetch --detail with-ids` 拿到 block id，再 `docs +update` 定点替换；不要整篇重写（会丢用户手改的段落）。

## 自检清单（交付前逐条打勾）

- [ ] 文档在正确的产品 / 正确子目录下，标题符合命名规范
- [ ] 台账有这一行，F 列链接指向**新租户**的产品文件夹
- [ ] Base 有这一条，四件必填齐全（产品 / 一句话结论 / 来源等级 / 失效条件）
- [ ] 同一产品只有一条 `现行`
- [ ] 卡片已刷新（长线：版本三项；首发：表现数据）
- [ ] 回复里给出文档链接 + 表链接，并说明这次是新增还是补录
