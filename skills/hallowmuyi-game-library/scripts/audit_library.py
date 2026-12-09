#!/usr/bin/env python3
"""游戏知识库三方对账（只读）。

台账 library-catelog ↔ 产品文件夹 game-library ↔ 资料索引 Base，
输出一份 Markdown 巡检报告：孤儿、结构缺口、索引必填缺失、时效异常。

用法：
    python audit_library.py --out audit.md
    python audit_library.py --lark-cli "C:\\path\\lark-cli.exe" --skip-structure

依赖：lark-cli（已登录，--as user）。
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
INDEX_BASE = "L2K8bXfAcaESMUsQFU3cCFuX6bh"
INDEX_TABLE = "tbl0W4XEZqTv4QEG"

CARD_MAP = {"长线运营": "产品现状卡", "首发型": "首发卡"}
GENERIC_FOLDERS = {"通用资料", "模板"}
DIRS_MAP = {
    "长线运营": ["01_版本更新", "02_数据报告", "03_素材与参考", "04_分析沉淀"],
    "首发型": ["01_版本与DLC", "02_表现与口碑", "03_分析与拆解"],
}
REQUIRED_INDEX = ["产品", "一句话结论", "来源等级", "失效条件"]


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
    sys.exit("找不到 lark-cli：用 --lark-cli 指定路径，或把 lark-cli 放进 PATH。")


CLI = None


def call(args):
    r = subprocess.run([CLI] + args, capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0 or not r.stdout.strip():
        raise RuntimeError(f"lark-cli 失败：{' '.join(args)}\n{r.stderr[:800]}")
    out = r.stdout.strip()
    if not out.startswith("{"):
        raise RuntimeError(f"非 JSON 输出：{out[:200]}")
    obj = json.loads(out)
    if not obj.get("ok"):
        raise RuntimeError(f"接口报错：{json.dumps(obj.get('error'), ensure_ascii=False)[:500]}")
    return obj.get("data") or {}


def read_catelog():
    data = call(["sheets", "+csv-get", "--spreadsheet-token", CATELOG_SHEET,
                 "--range", "Sheet1!A1:J400", "--as", "user"])
    rows = list(csvmod.reader(io.StringIO(data.get("csv", ""))))
    header, body = rows[0], [r for r in rows[1:] if any(c.strip() for c in r)]
    return [dict(zip(header, r + [""] * (len(header) - len(r)))) for r in body]


def list_folder(token):
    files, page = [], ""
    while True:
        params = {"folder_token": token, "page_size": 200}
        if page:
            params["page_token"] = page
        data = call(["drive", "files", "list", "--params", json.dumps(params, ensure_ascii=False),
                     "--as", "user", "--format", "json"])
        files.extend(data.get("files", []))
        page = data.get("next_page_token") if data.get("has_more") else ""
        if not page:
            return files


def read_index():
    fields, rows = [], []
    offset = 0
    while True:
        data = call(["base", "+record-list", "--base-token", INDEX_BASE,
                     "--table-id", INDEX_TABLE, "--limit", "200", "--offset", str(offset),
                     "--field-id", "资料标题", "--field-id", "产品", "--field-id", "时效状态",
                     "--field-id", "失效条件", "--field-id", "来源等级", "--field-id",
                     "一句话结论", "--field-id", "原链接", "--as", "user", "--format", "json"])
        if not fields:
            fields = data.get("fields", [])
        chunk = data.get("data", [])
        if not chunk:
            break
        rows.extend(chunk)
        if not data.get("has_more", False):
            break
        offset += len(chunk)
    return fields, rows


def catelog_links(rows):
    """统计台账 F 列（飞书文件夹跳转）的链接域名分布。

    cells-get 一次读 250 个带超链接的单元格会超 50KB 被写到文件，
    所以按 50 行一段读，保持结果内联返回。
    """
    hosts = {"my": 0, "old": 0, "other": 0, "empty": 0}
    samples = []
    last = rows + 1  # 数据从第 2 行开始
    for start in range(2, last + 1, 50):
        end = min(start + 49, last)
        data = call(["sheets", "+cells-get", "--spreadsheet-token", CATELOG_SHEET,
                     "--range", f"Sheet1!F{start}:F{end}", "--as", "user"])
        if data.get("output_path"):
            continue  # 仍被写文件，跳过这一段，不猜内容
        for rng in data.get("ranges", []):
            for row in rng.get("cells", []):
                for cell in row:
                    link = ""
                    for rt in cell.get("rich_text") or []:
                        if rt.get("link"):
                            link = rt["link"]
                            break
                    if not link:
                        hosts["empty"] += 1
                    elif "my.feishu.cn" in link:
                        hosts["my"] += 1
                    elif "scnomydbegql.feishu.cn" in link:
                        hosts["old"] += 1
                        if len(samples) < 3:
                            samples.append(link)
                    else:
                        hosts["other"] += 1
    return hosts, samples


def strip_prefix(name):
    return re.sub(r"^【[^】]*】\s*", "", name).strip()


def urls(text):
    return re.findall(r"https?://[^\s\])]+", text or "")


def main():
    global CLI
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="audit.md")
    ap.add_argument("--lark-cli", default=None)
    ap.add_argument("--skip-structure", action="store_true", help="跳过逐产品列目录（省时间）")
    args = ap.parse_args()
    CLI = resolve_cli(args.lark_cli)

    catelog = read_catelog()
    folders = list_folder(PRODUCT_ROOT)
    index_fields, index_rows = read_index()

    folder_by_name = {f["name"]: f for f in folders if f.get("type") == "folder"}
    catalog_name = {r["游戏名"].strip() for r in catelog}
    idx = {n: i for i, n in enumerate(index_fields)}

    out = ["# 游戏知识库巡检报告", ""]
    out.append(f"- 台账：{len(catelog)} 个产品")
    out.append(f"- 产品文件夹：{len(folder_by_name)} 个")
    out.append(f"- 索引记录：{len(index_rows)} 条（{len(index_fields)} 字段）")
    out.append("")

    # 1. 台账 ↔ 文件夹
    no_folder, orphan_folder = [], []
    for r in catelog:
        name = r["游戏名"].strip()
        if not any(strip_prefix(k) == name for k in folder_by_name):
            no_folder.append(r)
    for k, f in folder_by_name.items():
        if k in GENERIC_FOLDERS:
            continue
        if strip_prefix(k) not in catalog_name:
            orphan_folder.append((k, f["token"]))

    out += ["## 1. 台账 ↔ 文件夹", "",
            f"- 台账有、文件夹缺：**{len(no_folder)}**",
            f"- 文件夹有、台账缺：**{len(orphan_folder)}**", ""]
    if no_folder:
        groups = {}
        for r in no_folder:
            groups.setdefault(r["主类型"] or "未分类", []).append(r["游戏名"])
        out.append("待补文件夹（按主类型分组）：")
        for k in sorted(groups, key=lambda x: -len(groups[x])):
            out.append(f"- **{k}**（{len(groups[k])}）：{'、'.join(groups[k][:12])}" + ("……" if len(groups[k]) > 12 else ""))
        out.append("")
    if orphan_folder:
        out.append("文件夹不在台账：")
        for name, tok in orphan_folder:
            out.append(f"- `{name}` / `{tok}`")
        out.append("")

    links, link_samples = catelog_links(len(catelog))
    out.append(
        f"- 台账 F 列链接：my.feishu.cn **{links['my']}** / 旧租户 **{links['old']}** / 其它域名 {links['other']} / 空 {links['empty']}"
    )
    if link_samples:
        out.append("  旧租户样例：")
        for u in link_samples:
            out.append(f"  - {u}")
    out.append("")

    # 2. 关键产品结构
    if not args.skip_structure:
        out += ["## 2. 关键产品结构", ""]
        problems = []
        checked = 0
        for r in catelog:
            if r["产品重要性"].strip() != "关键产品":
                continue
            key = next((k for k in folder_by_name if strip_prefix(k) == r["游戏名"].strip()), None)
            if not key:
                continue
            checked += 1
            children = list_folder(folder_by_name[key]["token"])
            names = [c["name"] for c in children]
            lifecycle = r["生命周期类型"].strip() or "长线运营"
            want_dirs = DIRS_MAP.get(lifecycle, DIRS_MAP["长线运营"])
            want_card = CARD_MAP.get(lifecycle, "产品现状卡")
            miss_dirs = [d for d in want_dirs if d not in names]
            miss_card = not any(want_card in n for n in names)
            if miss_dirs or miss_card:
                problems.append((key, lifecycle, miss_dirs, miss_card))
        out.append(f"已检查 {checked} 个关键产品（{len(problems)} 个有问题）：")
        for key, lifecycle, miss_dirs, miss_card in problems:
            detail = []
            if miss_dirs:
                detail.append("缺目录 " + "、".join(miss_dirs))
            if miss_card:
                detail.append("卡片待确认")
            out.append(f"- `{key}`（{lifecycle}）：" + "；".join(detail))
        out.append("")

    # 3. 索引必填与产品覆盖
    missing = {k: 0 for k in REQUIRED_INDEX}
    empty_examples = []
    products, current, bad_history, old_host = {}, {}, [], []
    for row in index_rows:
        vals = {k: row[idx[k]] if idx.get(k) is not None and idx[k] < len(row) else None for k in idx}
        for k in REQUIRED_INDEX:
            if not vals.get(k):
                missing[k] += 1
                if len(empty_examples) < 5:
                    empty_examples.append((vals.get("资料标题"), k))
        prod = (vals.get("产品") or [None])[0]
        if prod:
            products[prod] = products.get(prod, 0) + 1
        state = (vals.get("时效状态") or [""])[0]
        cond = vals.get("失效条件") or ""
        if state == "现行" and prod:
            current[prod] = current.get(prod, 0) + 1
        if state == "历史" and "暂无" in cond:
            bad_history.append((prod, vals.get("资料标题"), cond))
        for u in urls(vals.get("原链接")):
            if "scnomydbegql.feishu.cn" in u or "feishu.cn" in u and "my.feishu.cn" not in u:
                old_host.append((prod, vals.get("资料标题"), u))
                break

    out += ["## 3. 索引质量", "",
            f"- 产品覆盖：{len(products)} 个产品（" + "、".join(f"{k} {v}" for k, v in sorted(products.items(), key=lambda x: -x[1])[:10]) + "）",
            f"- 必填缺失：{missing}", ""]
    if empty_examples:
        out.append("缺项样例：")
        for title, field in empty_examples:
            out.append(f"- `{title}` 缺 **{field}**")
        out.append("")
    if current:
        multi = {k: v for k, v in current.items() if v > 1}
        out.append(f"- `现行` 条数：正常 {len(current) - len(multi)} 个产品，**多余现行 {len(multi)} 个产品**")
        for k, v in sorted(multi.items(), key=lambda x: -x[1]):
            out.append(f"  - {k}：{v} 条")
        out.append("")
    if bad_history:
        out.append(f"- `历史` 但失效条件写「暂无」：**{len(bad_history)}** 条（前 5 例）")
        for prod, title, cond in bad_history[:5]:
            out.append(f"  - {prod} / `{title}`：{cond}")
        out.append("")
    if old_host:
        out.append(f"- 原链接指向旧域名/非 my.feishu.cn：**{len(old_host)}** 条（前 5 例）")
        for prod, title, u in old_host[:5]:
            out.append(f"  - {prod} / `{title}`：{u}")
        out.append("")

    out += ["## 4. 建议动作", "",
            "1. 收敛多余 `现行`（检索最容易出错的地方），每产品只留最新一条。",
            "2. 给空字段补值，缺「失效条件」的记录优先补。",
            "3. 台账无文件夹的产品按品类优先级分批建档；文件夹不在台账的先补台账行。",
            "4. 台账 F 列与索引原链接统一改回 `my.feishu.cn`。",
            ""]

    text = "\n".join(out)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(text)
    print(text)


if __name__ == "__main__":
    main()
