#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公告 spec / 飞书 XML 自检。

用法:
    python check_announce_doc.py spec.json
    python check_announce_doc.py spec.json doc.xml
退出码: 0 通过；1 有错误（错误逐条打印）；2 仅警告。
"""
import json
import re
import sys
import xml.etree.ElementTree as ET

TITLE_RE = re.compile(r"^\[.+\]_(版本更新|周更公告|赛季更新|活动公告)_.+_\d{8}$")
KIND_SET = {"加强", "削弱", "重做", "未分类", "调整"}
REQUIRED_META = ("版本 / 公告", "上线日期", "更新类型", "公告来源", "本篇整理人")
SECTIONS = ["元信息", "一句话结论", "关键改动（中文精编）",
            "改动趋势与设计意图", "完整改动清单（官方原文 + 中文译文）", "来源与整理说明"]

errors, warns = [], []


def err(msg):
    errors.append(msg)


def warn(msg):
    warns.append(msg)


def check_title(spec):
    t = spec.get("title", "")
    if not TITLE_RE.match(t):
        err("标题不符合 [产品]_<类型>_<版本名>_<YYYYMMDD>: %r" % t)


def check_meta(spec):
    meta = spec.get("meta", {})
    for k in REQUIRED_META:
        if not str(meta.get(k, "")).strip():
            err("meta 缺少字段: %s" % k)
    url = str(meta.get("公告来源", ""))
    if url and not url.startswith("http"):
        err("meta.公告来源 不是链接: %r" % url)
    if "更新类型" in meta and not re.search(r"\d", str(meta["更新类型"])):
        warn("meta.更新类型 没写规模数字（如 5 名英雄 / 12 项）")


def check_highlights(spec):
    hl = spec.get("highlights", [])
    if not 3 <= len(hl) <= 12:
        err("highlights 应为 3–12 条，当前 %d" % len(hl))
    for i, h in enumerate(hl):
        if len(h) > 220:
            warn("highlights[%d] 超过 220 字，建议压缩" % i)
        if not re.search(r"\d", h):
            warn("highlights[%d] 没数字，结论不够硬" % i)


def check_changes(spec):
    ch = spec.get("changes", [])
    if not 2 <= len(ch) <= 20:
        err("changes 应为 2–20 行（热修可只有 2–3 行），当前 %d" % len(ch))
    for i, row in enumerate(ch):
        if len(row) != 3:
            err("changes[%d] 应为 3 列，当前 %d" % (i, len(row)))
    mods = [r[0] for r in ch if len(r) == 3]
    if len(set(mods)) != len(mods):
        warn("changes 模块名有重复，合并同类项")


def check_trend(spec):
    tr = spec.get("trend", [])
    if not 3 <= len(tr) <= 9:
        err("trend 应为 3–9 条，当前 %d" % len(tr))
    for i, (head, body) in enumerate(tr):
        if len(body) < 60:
            warn("trend[%d] 正文过短（%d 字），判断缺证据" % (i, len(body)))
        if not head.strip().endswith(("。", "：", "?", "！", "）")):
            warn("trend[%d] 标题建议以句号/冒号结尾: %r" % (i, head))


def check_rows(spec, key, name_field):
    rows = spec.get(key, [])
    seen = set()
    for i, r in enumerate(rows):
        if not str(r.get("zh", "")).strip():
            err("%s[%d].zh 为空（缺译文）" % (key, i))
        if not str(r.get("raw", "")).strip():
            err("%s[%d].raw 为空（缺英文原文）" % (key, i))
        if r.get("kind") and r["kind"] not in KIND_SET:
            err("%s[%d].kind 非法: %r" % (key, i, r.get("kind")))
        if not str(r.get(name_field, "")).strip():
            err("%s[%d].%s 为空" % (key, i, name_field))
        sig = (r.get(name_field), r.get("ability"), r.get("zh"))
        if sig in seen:
            warn("%s[%d] 重复条目: %s" % (key, i, r.get("zh", "")[:30]))
        seen.add(sig)


def check_source(spec):
    note = spec.get("source_note", [])
    if not note:
        err("source_note 为空（至少要写公告来源）")
    if not any("非官方" in str(n) or "整理人" in str(n) for n in note):
        warn("source_note 未声明译文/判断为整理人输出")


def check_xml(path):
    with open(path, encoding="utf-8") as f:
        content = f.read()
    try:
        root = ET.fromstring("<root>%s</root>" % content)
    except ET.ParseError as e:
        err("XML 不合法: %s" % e)
        return
    h1 = [e.text for e in root.iter("h1")]
    if h1 != SECTIONS:
        err("六节标题不齐/顺序不对: %s" % h1)
    for i, t in enumerate(root.iter("table")):
        tbody = t.find("tbody")
        if tbody is None or len(list(tbody)) == 0:
            err("第 %d 张表没有数据行" % (i + 1))
    for ul in root.iter("ul"):
        if len(list(ul)) == 0:
            err("存在空列表")
    if content.count("<title>") != 1:
        err("title 节点数量异常: %d" % content.count("<title>"))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    with open(sys.argv[1], encoding="utf-8") as f:
        spec = json.load(f)

    check_title(spec)
    check_meta(spec)
    check_highlights(spec)
    check_changes(spec)
    check_trend(spec)
    check_rows(spec, "general", "topic")
    check_rows(spec, "notes", "topic")
    check_rows(spec, "heroes", "hero")
    check_rows(spec, "items", "item")
    check_source(spec)

    if len(sys.argv) >= 3:
        check_xml(sys.argv[2])

    for w in warns:
        print("WARN  %s" % w)
    for e in errors:
        print("ERROR %s" % e)
    print("---- %d error(s), %d warning(s)" % (len(errors), len(warns)))
    sys.exit(1 if errors else (2 if warns else 0))


if __name__ == "__main__":
    main()
