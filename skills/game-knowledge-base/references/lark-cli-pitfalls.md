# 已验证的 CLI 坑

只记踩过的，不写猜测。命令细节仍以对应 `lark-*` skill 的当前文档为准。

## lark-cli

| 现象 | 正确做法 |
|---|---|
| `docs +fetch --document-id xxx` 报 unknown flag | 只有 `--doc`，可传 token 或 URL |
| 以参数数组调 `subprocess.run([...])` 调 lark-cli 报 `LARKSUITE_CLI_APP_ID is set but no app secret` | 走 shell：`subprocess.run(cmd, shell=True)` |
| `drive files list --folder-token` 无参数 | 用 `--params '{"folder_token":"...","page_size":200}'`，结果在 `data.files` |
| `drive +search` 标题带高亮 | 标题在 `result_meta.title_highlighted`，先正则去 `<h>` 标签 |
| `base +record-update` 不存在 | 用 `+record-batch-update --json '{"update_records":{...}}'` |
| `base +record-list --format json` 当数组读 | 是 `data.data`（行）/ `data.fields`（字段名）/ `data.record_id_list`（同序 id） |
| `docs +fetch` 返回结构 | `data.document.{content, document_id, revision_id, title, url}`；`content` 即飞书 XML |
| 建文档落目录 | `docs +create --doc-format xml --content "@./x.xml" --parent-token <文件夹 token>`，父 token 直接传 Drive 文件夹 |
| 局部改一段 | `docs +update --command str_replace --pattern "旧" --content "新"`；同段多处改合并成一次 `block_replace` |
| 读文档定位 block | `docs +fetch --scope keyword --keyword "a\|b" --detail with-ids` |

## Windows / PowerShell

- 文件内容一律 `@./相对路径` 或 `@绝对路径` 传给 CLI；不要用管道或 `Get-Content` 中转（会重编码非 ASCII）。
- 写 JSON 落地用 Python `open(..., encoding="utf-8")`，不要 `>` 重定向。
- `&&` 在 pwsh 7 可用，但 CLI 调用建议一次一条，出错时好定位。

## 抓取

- 同一 URL 二次抓取可能返回压缩版（`page offset out of range` / token 总数骤降）：给 URL 加 `?x=1` 破缓存，再按 pagination 续读。
- 年份索引页常 `link dead`：直接猜具体日期页更快。
- 只读首页会漏英雄/道具明细：必须读到 `end_offset == total_length`。
