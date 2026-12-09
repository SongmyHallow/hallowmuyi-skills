#!/usr/bin/env python3
"""修复台账 F 列（飞书文件夹跳转）的旧租户超链接（只碰超链接，不动其它列）。

旧租户 scnomydbegql.feishu.cn 的目录链接统一改指 my.feishu.cn 下同名产品文件夹，
映射依据是 A 列「游戏名」与产品文件夹名去掉【…】前缀后完全一致。

用法：
    python fix_catelog_links.py                 # 只体检，不写
    python fix_catelog_links.py --apply         # 执行修复并回读校验
    python fix_catelog_links.py --lark-cli "C:\\path\\lark-cli.exe" --apply
"""

import argparse
import csv as csvmod
import glob
import io
import json
import os
import re
import shutil
import subprocess
import sys

PRODUCT_ROOT = "GjwufECr6liKovdREUScqoIR6xf"
CATELOG_SHEET = "NveHs6lBSh06ojtQqijceQGq6mh"
SHEET_NAME = "Sheet1"
NEW_BASE = "https://my.feishu.cn/drive/folder/"
OLD_HOST = "scnomydbegql.feishu.cn"
BATCH = 40

CLI = None


def resolve_cli(explicit=None):
    for cand in (explicit, os.environ.get("LARK_CLI")):
        if cand and os.path.exists(cand):
            return cand
    found = shutil.which("lark-cli")
    if found:
        return found
    pattern = os.path.join(
        os.environ.get("LOCALAPPDATA", ""),
        "DoubaoWork", "User Data", "Profile *", "sandbox_envs_dir", "envs", "*",
        "override_dlcs", "lark-cli.exe",
    )
    hits = glob.glob(pattern)
    if hits:
        return sorted(hits, key=os.path.getmtime)[-1]
    sys.exit("找不到 lark-cli：用 --lark-cli 指定路径。")


def call(args):
    r = subprocess.run([CLI] + args, capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0 or not r.stdout.strip():
        raise RuntimeError(f"lark-cli 失败：{' '.join(args[:4])}…\n{r.stderr[:800]}")
    obj = json.loads(r.stdout)
    if not obj.get("ok"):
        raise RuntimeError(f"接口报错：{json.dumps(obj.get('error'), ensure_ascii=False)[:500]}")
    return obj.get("data") or {}


def read_catelog():
    data = call(["sheets", "+csv-get", "--spreadsheet-token", CATELOG_SHEET,
                 "--range", "Sheet1!A1:J400", "--as", "user"])
    rows = list(csvmod.reader(io.StringIO(data.get("csv", ""))))
    return rows[0], [r for r in rows[1:] if any(c.strip() for c in r)]


def list_folders():
    out, page = {}, ""
    while True:
        params = {"folder_token": PRODUCT_ROOT, "page_size": 200}
        if page:
            params["page_token"] = page
        data = call(["drive", "files", "list", "--params", json.dumps(params, ensure_ascii=False),
                     "--as", "user", "--format", "json"])
        for f in data.get("files", []):
            out[f["name"]] = f["token"]
        page = data.get("next_page_token") if data.get("has_more") else ""
        if not page:
            return out


def read_links(rows):
    """返回 {行号: (文本, 链接)}，按 50 行一段读，避免结果被写到文件。"""
    links = {}
    last = rows + 1
    for start in range(2, last + 1, 50):
        end = min(start + 49, last)
        data = call(["sheets", "+cells-get", "--spreadsheet-token", CATELOG_SHEET,
                     "--range", f"Sheet1!F{start}:F{end}", "--as", "user"])
        if data.get("output_path"):
            raise RuntimeError(f"F{start}:F{end} 结果被写入文件（{data['output_path']}），请缩小分段")
        for rng in data.get("ranges", []):
            for i, row in enumerate(rng.get("cells", [])):
                row_no = rng["row_indices"][i]
                cell = row[0]
                text, link = "", ""
                for rt in cell.get("rich_text") or []:
                    if rt.get("link"):
                        text, link = rt.get("text", "点击跳转"), rt["link"]
                        break
                links[row_no] = (cell.get("value") or text or "点击跳转", link)
    return links


def strip_prefix(name):
    return re.sub(r"^【[^】]*】\s*", "", name).strip()


def main():
    global CLI
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="真正写入；不加只做体检")
    ap.add_argument("--lark-cli", default=None)
    args = ap.parse_args()
    CLI = resolve_cli(args.lark_cli)

    header, rows = read_catelog()
    name_col = header.index("游戏名")
    folders = list_folders()
    by_product = {strip_prefix(n): t for n, t in folders.items()}
    links = read_links(len(rows))

    plan, unmatched, ok = [], [], 0
    for i, r in enumerate(rows):
        row_no = i + 2
        name = r[name_col].strip()
        text, link = links.get(row_no, ("点击跳转", ""))
        if link and "my.feishu.cn" in link:
            ok += 1
            continue
        token = by_product.get(name)
        if not token:
            unmatched.append((row_no, name, link))
            continue
        new_link = NEW_BASE + token
        if link == new_link:
            ok += 1
            continue
        plan.append((row_no, name, link, new_link, text))

    print(f"台账 {len(rows)} 行：已是新链接 {ok}，待修 {len(plan)}，未匹配到文件夹 {len(unmatched)}")
    for item in plan[:10]:
        print(f"  F{item[0]} {item[1]}：{item[2] or '(空)'} → {item[3]}")
    if len(plan) > 10:
        print(f"  …… 其余 {len(plan) - 10} 条同理")
    for row_no, name, link in unmatched[:10]:
        print(f"  未匹配：F{row_no} {name}（原链接 {link or '空'}）")

    if not args.apply or not plan:
        return

    done = 0
    for i in range(0, len(plan), BATCH):
        chunk = plan[i:i + BATCH]
        writes = [{
            "sheet_name": SHEET_NAME,
            "range": f"F{row_no}:F{row_no}",
            "cells": [[{"rich_text": [{"type": "link", "text": text or "点击跳转", "link": new_link}]}]],
        } for row_no, _name, _old, new_link, text in chunk]
        call(["sheets", "+cells-set", "--spreadsheet-token", CATELOG_SHEET,
              "--writes", json.dumps(writes, ensure_ascii=False), "--as", "user"])
        done += len(chunk)
        print(f"已写入 {done}/{len(plan)}")

    after = read_links(len(rows))
    residual = [(n, links[n][1]) for n in after if after[n][1] and "my.feishu.cn" not in after[n][1]]
    print(f"回读：仍非 my.feishu.cn 的链接 {len(residual)} 条")
    for row_no, link in residual[:5]:
        print(f"  F{row_no} {link}")


if __name__ == "__main__":
    main()
