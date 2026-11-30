#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公告 spec JSON → 飞书文档 XML（六节体例）。

用法:
    python build_announce_doc.py spec.json --out doc.xml
    python build_announce_doc.py spec.json --out doc.xml --no-items
输出: 写入 XML 文件，并在 stdout 打印各节计数。
"""
import argparse
import json
import os
import re
import sys

ALLOWED_TAGS = ("b", "strong", "i", "u", "br")

REQUIRED_META = ("版本 / 公告", "上线日期", "更新类型", "公告来源")

KIND_SET = {"加强", "削弱", "重做", "未分类", "调整"}


def esc(text):
    """转义 XML 特殊字符，但保留白名单富文本标签。"""
    s = str(text)
    keep = {}

    def stash(m):
        key = "\x00T%d\x00" % len(keep)
        keep[key] = m.group(0)
        return key

    tag_re = re.compile(r"</?(?:%s)(?:\s[^>]*)?/?>" % "|".join(ALLOWED_TAGS))
    s = tag_re.sub(stash, s)
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    for key, val in keep.items():
        s = s.replace(key, val)
    return s


def table(cols, head, rows):
    """cols: 列宽列表；head: 表头字符串列表；rows: 已拼好的 <td> 串列表。"""
    cg = "".join('<col width="%s"/>' % c for c in cols)
    th = "".join(
        '<th background-color="light-gray"><p>%s</p></th>' % esc(h) for h in head
    )
    body = "".join("<tr>%s</tr>" % r for r in rows)
    return (
        "<table><colgroup>%s</colgroup><thead><tr>%s</tr></thead>"
        "<tbody>%s</tbody></table>" % (cg, th, body)
    )


def build(spec):
    parts = []
    title = spec["title"]
    parts.append("<title>%s</title>" % esc(title))

    # 1 元信息
    meta = spec.get("meta", {})
    missing = [k for k in REQUIRED_META if not meta.get(k)]
    if missing:
        raise ValueError("meta 缺少必填字段: %s" % ", ".join(missing))
    parts.append("<h1>元信息</h1>")
    rows = []
    for k, v in meta.items():
        cell = '<a href="%s">%s</a>' % (esc(v), esc(v)) if str(v).startswith("http") else esc(v)
        rows.append("<td><p><b>%s</b></p></td><td><p>%s</p></td>" % (esc(k), cell))
    parts.append(table([180, 640], ["字段", "内容"], rows))

    # 2 一句话结论
    parts.append("<h1>一句话结论</h1><ul>")
    for h in spec.get("highlights", []):
        parts.append("<li>%s</li>" % esc(h))
    parts.append("</ul>")

    # 3 关键改动
    parts.append("<h1>关键改动（中文精编）</h1>")
    rows = [
        "<td><p>%s</p></td><td><p>%s</p></td><td><p>%s</p></td>"
        % (esc(r[0]), esc(r[1]), esc(r[2]))
        for r in spec.get("changes", [])
    ]
    if rows:
        parts.append(table([130, 440, 250], ["模块", "改动内容", "数值 / 效果"], rows))

    # 4 趋势与设计意图
    trend = spec.get("trend", [])
    if trend:
        parts.append("<h1>改动趋势与设计意图</h1>")
        parts.append("<p>以上为整理人基于公告内容的判断，非官方表述；用于检索与复盘，具体数值以官方原文为准。</p>")
        for head, body in trend:
            parts.append("<h2>%s</h2>" % esc(head))
            parts.append("<p>%s</p>" % esc(body))

    # 5 完整改动清单
    parts.append("<h1>完整改动清单（官方原文 + 中文译文）</h1>")
    parts.append("<p>%s</p>" % esc(spec.get("full_note", "以下按官方公告分区逐条保留原文，未做删减；数值以原文为准。")))

    general = spec.get("general", [])
    if general:
        parts.append("<h2>通用机制（%d 项）</h2>" % len(general))
        rows = [
            "<td><p><b>%s</b></p></td><td><p>%s</p></td><td><p>%s</p></td>"
            % (esc(g.get("topic", "")), esc(g.get("zh", "")), esc(g.get("raw", "")))
            for g in general
        ]
        parts.append(table([120, 360, 340], ["项目", "中文译文", "官方原文"], rows))

    notes = spec.get("notes", [])
    if notes:
        parts.append("<h2>补充备注（%d 条）</h2>" % len(notes))
        rows = [
            "<td><p><b>%s</b></p></td><td><p>%s</p></td><td><p>%s</p></td>"
            % (esc(n.get("topic", "")), esc(n.get("zh", "")), esc(n.get("raw", "")))
            for n in notes
        ]
        parts.append(table([120, 360, 340], ["项目", "中文译文", "官方原文"], rows))

    heroes = spec.get("heroes", [])
    if heroes:
        parts.append("<h2>英雄（%d 名 / %d 条）</h2>" % (len({h["hero"] for h in heroes}), len(heroes)))
        rows = [
            "<td><p><b>%s</b></p></td><td><p>%s</p></td><td><p>%s</p></td><td><p>%s</p></td><td><p>%s</p></td>"
            % (esc(h.get("hero", "")), esc(h.get("ability", "")), esc(h.get("kind", "")),
               esc(h.get("zh", "")), esc(h.get("raw", "")))
            for h in heroes
        ]
        parts.append(table([100, 150, 70, 330, 150],
                           ["英雄", "技能 / 条目", "类型", "中文译文", "官方原文"], rows))

    items = spec.get("items", [])
    if items:
        parts.append("<h2>道具（%d 件 / %d 条）</h2>" % (len({i["item"] for i in items}), len(items)))
        rows = [
            "<td><p><b>%s</b></p></td><td><p>%s</p></td><td><p>%s</p></td><td><p>%s</p></td><td><p>%s</p></td>"
            % (esc(i.get("item", "")), esc(i.get("ability", "—")), esc(i.get("kind", "")),
               esc(i.get("zh", "")), esc(i.get("raw", "")))
            for i in items
        ]
        parts.append(table([120, 130, 70, 330, 150],
                           ["道具", "技能 / 条目", "类型", "中文译文", "官方原文"], rows))

    # 6 来源与整理说明
    parts.append("<h1>来源与整理说明</h1>")
    for line in spec.get("source_note", []):
        if line.startswith("http"):
            parts.append('<p><a href="%s">%s</a></p>' % (esc(line), esc(line)))
        else:
            parts.append("<p>%s</p>" % esc(line))

    return "\n".join(parts)


def main():
    ap = argparse.ArgumentParser(description="公告 spec JSON → 飞书 XML")
    ap.add_argument("spec", help="spec JSON 路径")
    ap.add_argument("--out", required=True, help="输出 XML 路径")
    ap.add_argument("--no-items", action="store_true", help="忽略 items 区（无道具改动时）")
    args = ap.parse_args()

    with open(args.spec, encoding="utf-8") as f:
        spec = json.load(f)
    if args.no_items:
        spec["items"] = []

    xml = build(spec)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(xml)

    print("wrote %s (%d chars)" % (args.out, len(xml)))
    print("  general %d | notes %d | heroes %d | items %d | trend %d | changes %d"
          % (len(spec.get("general", [])), len(spec.get("notes", [])),
             len(spec.get("heroes", [])), len(spec.get("items", [])),
             len(spec.get("trend", [])), len(spec.get("changes", []))))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("ERROR: %s" % e, file=sys.stderr)
        sys.exit(1)
