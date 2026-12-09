# lark-cli 速查与坑

## 常量

```
产品目录   GjwufECr6liKovdREUScqoIR6xf
库根       At7QfVN6ClZ1MkdjvAPcD3xl6Md
台账       NveHs6lBSh06ojtQqijceQGq6mh  (Sheet1 / 0b1fe6 / A:J)
日记       SBONsNNEFhF0XotpKndcd3BT6eh
索引 Base  L2K8bXfAcaESMUsQFU3cCFuX6bh  (tbl0W4XEZqTv4QEG)
录入人     ou_e658cbd29bcb252df9460ab694f538cc / 不弯的香蕉
```

## 读

```powershell
lark-cli drive +search --query "关键词" --as user --format json
lark-cli drive files list --params "@C:\Users\<你>\AppData\Local\Temp\p.json" --as user --format json
lark-cli docs +fetch --doc "<URL或token>" --scope outline --max-depth 3 --as user
lark-cli sheets +csv-get --spreadsheet-token <token> --range "Sheet1!A1:J251" --as user
lark-cli base +field-list --base-token L2K8bXfAcaESMUsQFU3cCFuX6bh --table-id tbl0W4XEZqTv4QEG --as user --format json
lark-cli base +record-list --base-token <base> --table-id <tbl> --limit 200 --offset 0 --as user --format json
```

## 写

```powershell
lark-cli drive +create-folder --folder-token <父> --name "【品类】产品名" --as user
lark-cli docs +create --doc-format xml --content "@./doc.xml" --parent-token <文件夹> --as user
lark-cli docs +update --doc "<URL>" --command str_replace --pattern "旧" --content "新" --as user
lark-cli sheets +csv-put --spreadsheet-token <token> --sheet-name Sheet1 --start-cell A252 --csv "@./row.csv" --as user
lark-cli sheets +cells-set --spreadsheet-token <token> --sheet-name Sheet1 --range "F252:F252" --cells "@./f.json"
lark-cli base +manage-select-options --base-token <base> --table-id <tbl> --field-id "产品" --json "<ops>"
lark-cli base +record-batch-create --base-token <base> --table-id <tbl> --json "@./rec.json" --as user
lark-cli base +record-batch-update --base-token <base> --table-id <tbl> --json "@./upd.json" --as user
lark-cli drive +update-title --token "<URL>" --title "新标题" --as user
```

## 已验证的坑

| 现象 | 原因 / 正确做法 |
|---|---|
| `--params` 报 `invalid format, expected JSON object` | Windows PowerShell 5.1 把参数里的双引号吃掉。改用 `--params "@C:\...\x.json"`，脚本里则用 Python `subprocess.run([...])` 把整段 JSON 当单个 argv 传 |
| `--file ... is outside the built-in allowlist` | `@文件` 只允许 cwd、`%LOCALAPPDATA%\Temp`、`~/files`、`~/.doubao` 等根目录，放 `Temp` 最省事 |
| Python 里 `subprocess.run("lark-cli ...", shell=True)` 返回空 | `lark-cli.exe` 在 agent 注入的 sandbox 目录里，普通 python 进程 PATH 找不到；用 argv 数组 + 显式绝对路径（`Get-Command lark-cli` 取 Source） |
| `drive files list --folder-token` 不存在 | 只有 `--params`；`folder_token` 必须放进 JSON |
| `docs +fetch --document-id` 不存在 | 只有 `--doc`，可传 URL 或 token |
| `base +record-update` 不存在 | 只有 `+record-batch-update`，`{"update_records":{"recXXX":{...}}}` |
| `base +record-list --format json` 当数组读 | 是 `data.data`（行）/ `data.fields`（列名）/ `data.record_id_list`（同序 id）；每页最多 200，用 `--offset` 翻 |
| `base +field-update` 改选项后选项没了 | 它是全量 PUT；**加/改/删选项只用 `+manage-select-options`** |
| `sheets +csv-put --start-cell "A252:J252"` 报错 | 只接单个锚点格子，写成 `A252` |
| 按 CSV 行号算表格行 | `+csv-get` 返回 `row_indices` / `col_indices`，用它们定位，别自己数 |
| 索引写入后 `产品` 为空 | 该产品不在「产品」字段选项里，先 `+manage-select-options` 加 |
| 台账 F 列链接指向 `scnomydbegql.feishu.cn` | 旧租户副本；重写成 `https://my.feishu.cn/drive/folder/<新 token>` |
| `drive +search` 返回好几份同名 | 只认 `my.feishu.cn` 且在 `game-library` 下的；可以用父目录 token 反查 |
| 目录返回 8 万字节 JSON 灌爆上下文 | 管道给 `ConvertFrom-Json \| Select-Object type,name,token` 只留需要的字段 |
| 产品目录只返回 200 个文件夹 | `drive files list` 单页上限 200，产品目录已有 252 个，必须按 `next_page_token` 翻页 |
| `+cells-get` 读整列（250 个带链接单元格）只返回 `output_path` | 结果超 50KB 会写文件而不内联；按 50 行一段读，或直接读 `output_path` 指向的 JSON |
| 批量写超链接 | `+cells-set --writes` 一次最多 100 个区域；实际按 40 行一批写入更稳，写完必须回读校验 |
| 批量改名偶发 99991400 | 改名有速率限制，串行 + 退避重试 |

## 编码

- JSON / CSV / XML 一律 UTF-8 无 BOM 落盘，再用 `@文件` 传；不要在 PowerShell 里 `>` 重定向写中文。
- 报告与草稿写在当前任务目录，不要往技能安装目录写。
