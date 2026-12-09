# 检索与作答

企业语义检索对个人云盘与私有知识空间都返回空结果（已实测多次），**不要指望"搜一下飞书"**。四条定向路径：

| 要回答 | 路径 | 命令 |
|---|---|---|
| 这款游戏是什么 | 台账按游戏名定位 → 打开产品文件夹 → 读现状卡 / 首发卡 / 速览卡 | `sheets +csv-get` 查 A 列 + `docs +fetch` 卡片 |
| 某个机制 / 某版本改了什么 | 索引按「产品 + 主题标签」筛 → 取文档 token → 读原文段落 | `base +record-list --filter-json` + `docs +fetch --scope keyword` |
| 跨产品找同类做法 | 索引按主题标签筛多个产品，横向对比 | `base +record-list --filter-json`（`主题标签 intersects [...]`） |
| 这条信息现在还准吗 | 看时效状态与失效条件，再看发布日期 | 同一条记录的三个字段 |

## 命令

```powershell
# 台账里找这个产品（A 列 = 游戏名）
lark-cli sheets +csv-get --spreadsheet-token NveHs6lBSh06ojtQqijceQGq6mh --range "Sheet1!A1:J251" --as user

# 索引按产品筛（filter 传中文条件会触发 PowerShell 引号问题，用 @file）
lark-cli base +record-list --base-token L2K8bXfAcaESMUsQFU3cCFuX6bh `
  --table-id tbl0W4XEZqTv4QEG --limit 200 --filter-json "@C:\Users\<你>\AppData\Local\Temp\f.json" --as user --format json
# f.json: {"logic":"and","conditions":[["产品","is",["Deadlock"]],["主题标签","intersects",["英雄与平衡"]]]}

# 读原文（先定位，别整篇灌进上下文）
lark-cli docs +fetch --doc "https://my.feishu.cn/docx/<token>" --scope keyword --keyword "英雄|削弱|冷却" --detail with-ids --as user
```

索引读取规则：`--format json` 每页最多 200 条（共 336 条，要分页）；行数据在 `data.data`，列名在 `data.fields`，行 id 在 `data.record_id_list`，三者同序。只想看某几列就重复 `--field-id`，别整表拉。

## 回答模板（三段，不要写成百科）

```
结论：<一两句直接回答，能落到版本号/日期>
依据：<产品> 的《<文档标题>》（<日期>），<它说了什么> + 链接
时效：<现行 / 已被 <新版>（<日期>）取代>；本库共 <N> 条相关记录
```

- 跨产品对比时用表格：产品 / 做法 / 版本 / 一句话结论 / 是否现行，每行都要能点回文档。
- 很老的记录被引用时，先说"这条是历史记录"，再说当时的结论，避免被当成现状。

## 反面清单（做了就是错）

- 凭记忆回答版本号、在线人数、售价——库里没有就写没有。
- 只读索引的一行结论就当答案——索引是路标，答案在原文。
- 用公开搜索的结果冒充库内资料；外部信息必须标明"库外来源"。
- 拿旧版本的数据回答当前版本；不确定时效就明说。
- 说"我搜了知识库"却给不出文档标题和链接。

## 找不到时怎么办

1. 换同义词再查一次索引（"热修/补丁/minor update"、"赛季/排位"）。
2. 换路径：台账 → 文件夹 → 逐层列目录，看有没有没登记的文档（这本身就是一条对账线索，记进巡检报告）。
3. 还是找不到：明确说"库里没有这份资料"，并给出建议入库的位置与命名，不要现场编一份"看起来像"的答案。
