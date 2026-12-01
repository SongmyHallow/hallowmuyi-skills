#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""hallowmuyi.space 博客内容维护 CLI（只用 Python 标准库）。

覆盖两条主线：
  1. 文章：把 Markdown / 纯文本整理成博客文章并发布（posts publish）。
  2. 游戏书架：新增游戏，改评分 / 评价 / 封面 / 外链 / 版本记录 / 书架顺序。

认证：优先环境变量 BLOG_API_TOKEN（与 Worker secret API_TOKEN 一致）；
      没有 token 时可用 BLOG_ADMIN_PASSWORD 走 /api/login 换取 7 天 cookie。
      BLOG_BASE_URL 默认 https://hallowmuyi.space。
不直接碰 D1 / SQL；所有读写都走 /api/*，默认带乐观锁与 dry-run 支持。

常用：
  python blog_cli.py schema
  python blog_cli.py posts list --q 像素
  python blog_cli.py posts publish article.md --slug my-article --tags 随笔,技术
  python blog_cli.py games list
  python blog_cli.py games add --slug hades --title 哈迪斯 --cover https://...
  python blog_cli.py games rate hades 8.7
  python blog_cli.py games add-link hades --title "评测" --url https://... --type article
  python blog_cli.py layout add-featured hades
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

DEFAULT_BASE = "https://hallowmuyi.space"


def env_or_user(name: str) -> str:
    """读环境变量；Windows 下再回退到用户环境变量（无需重启父进程）。"""
    value = os.environ.get(name)
    if value:
        return value
    if os.name != "nt":
        return ""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as key:
            value, _ = winreg.QueryValueEx(key, name)
            return str(value or "")
    except OSError:
        return ""
TZ_SHANGHAI = timezone(timedelta(hours=8))
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FIELD_LABELS = {
    "title": "标题",
    "originalTitle": "原名",
    "cover": "封面",
    "summary": "简介",
    "developer": "开发商",
    "publisher": "发行商",
    "releaseDate": "发售日期",
    "addedAt": "加入日期",
    "officialUrl": "官网",
    "platforms": "平台",
    "genres": "类型",
    "relatedPosts": "关联文章",
    "scores": "媒体评分",
    "links": "外链",
    "timeline": "版本记录",
    "rating": "评分",
    "myReview": "评价",
    "draft": "状态",
}
CLEARABLE_GAME_FIELDS = {
    "originalTitle",
    "summary",
    "developer",
    "publisher",
    "releaseDate",
    "officialUrl",
    "platforms",
    "genres",
    "relatedPosts",
    "rating",
    "myReview",
}

_MISSING = object()


# --------------------------------------------------------------------------- #
# 基础工具
# --------------------------------------------------------------------------- #

def die(message: str, code: int = 1):
    print(f"错误: {message}", file=sys.stderr)
    raise SystemExit(code)


def today() -> str:
    return datetime.now(TZ_SHANGHAI).strftime("%Y-%m-%d")


def check_date(value: str) -> str:
    value = (value or "").strip()
    if not DATE_RE.match(value):
        die(f"日期格式应为 YYYY-MM-DD：{value!r}", 2)
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        die(f"日期不存在：{value!r}", 2)
    if parsed.strftime("%Y-%m-%d") != value:
        die(f"日期不存在：{value!r}", 2)
    return value


def check_slug(value: str) -> str:
    value = (value or "").strip()
    if not SLUG_RE.match(value):
        die("slug 只能包含小写字母、数字、连字符，且不能以连字符开头", 2)
    return value


def check_url(value: str, label: str = "URL") -> str:
    value = (value or "").strip()
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        die(f"{label} 必须是 http / https 绝对地址：{value!r}", 2)
    return value


def split_list(value: str | None) -> list[str]:
    if not value:
        return []
    out: list[str] = []
    for part in re.split(r"[,，、]", value):
        item = part.strip()
        if item and item not in out:
            out.append(item)
    return out


def normalize_tags(value) -> list[str]:
    if isinstance(value, list):
        parts = value
    else:
        parts = re.split(r"[,，、]", str(value or ""))
    out: list[str] = []
    for part in parts:
        tag = str(part).strip().lstrip("#").strip()
        if tag and tag not in out:
            out.append(tag)
    return out


def parse_rating(value: str | float | int) -> float | None:
    raw = str(value).strip().lower()
    if raw in {"clear", "none", "null", "未评分", "去掉", "-"}:
        return None
    try:
        rating = float(raw)
    except ValueError:
        die(f"评分必须是 0–10 的数字：{value!r}", 2)
    if not 0 <= rating <= 10:
        die("评分需要在 0 到 10 之间", 2)
    if abs(rating * 10 - round(rating * 10)) > 1e-9:
        die("评分最小单位是 0.1", 2)
    return round(rating, 1)


def parse_scores(value: str) -> list[dict]:
    out = []
    for part in split_list(value):
        if "=" not in part:
            die(f"媒体评分格式应为 来源=分数，例如 IGN=9.0/10：{part!r}", 2)
        source, score = part.split("=", 1)
        source, score = source.strip(), score.strip()
        if source and score:
            out.append({"source": source, "score": score})
    return out


def fmt_rating(value) -> str:
    if value is None:
        return "未评分"
    return f"{float(value):.1f}"


def load_json_file(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except OSError as exc:
        die(f"读不到文件 {path}: {exc}", 2)
    except json.JSONDecodeError as exc:
        die(f"{path} 不是合法 JSON：{exc}", 2)
    if not isinstance(data, dict):
        die(f"{path} 顶层必须是 JSON 对象", 2)
    return data


def print_json(value) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def json_or_text(raw: str):
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


def extract_error(payload) -> str:
    if isinstance(payload, dict):
        return str(payload.get("error") or payload.get("message") or "")
    if isinstance(payload, str):
        return payload
    return ""


# --------------------------------------------------------------------------- #
# HTTP 客户端
# --------------------------------------------------------------------------- #

class ApiError(Exception):
    def __init__(self, status: int, message: str, payload=None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.payload = payload


class Api:
    def __init__(self, base_url: str, token: str, timeout: float = 30, password: str = ""):
        self.base_url = base_url.rstrip("/")
        self.token = (token or "").strip()
        self.password = (password or "").strip()
        self.cookie = ""
        self.timeout = timeout

    def login(self, force: bool = False):
        if self.cookie and not force:
            return
        if not self.password:
            die("缺少 BLOG_ADMIN_PASSWORD，无法登录。", 2)
        data = json.dumps({"password": self.password}, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/api/login",
            data=data,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json; charset=utf-8",
                "User-Agent": "hallowmuyi-blog-cli/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8", "replace")
                set_cookie = response.headers.get("Set-Cookie", "")
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", "replace")
            payload = json_or_text(raw)
            message = extract_error(payload) or f"HTTP {exc.code}"
            if exc.code == 401:
                raise ApiError(401, f"管理员密码错误：{message}", payload) from None
            raise ApiError(exc.code, message, payload) from None
        except urllib.error.URLError as exc:
            die(f"无法连接 {self.base_url}：{exc.reason}")
        match = re.search(r"(?:^|[,;]\s*)hm_admin=([^;]+)", set_cookie)
        if not match:
            raise ApiError(500, f"登录成功但没有拿到 hm_admin cookie：{set_cookie[:200]}")
        self.cookie = f"hm_admin={match.group(1)}"

    def request(self, method: str, path: str, body=_MISSING, headers=None, auth=True, _auth_retry=True):
        if auth and not self.token and not self.password:
            die(
                "缺少认证信息：设置 BLOG_API_TOKEN（推荐），"
                "或设置 BLOG_ADMIN_PASSWORD 让 CLI 登录后台。",
                2,
            )
        request_headers = {
            "Accept": "application/json",
            "User-Agent": "hallowmuyi-blog-cli/1.0",
        }
        data = None
        if body is not _MISSING:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            request_headers["Content-Type"] = "application/json; charset=utf-8"
        if auth:
            if self.token:
                request_headers["Authorization"] = f"Bearer {self.token}"
            else:
                self.login()
                request_headers["Cookie"] = self.cookie
        if headers:
            request_headers.update(headers)

        request = urllib.request.Request(
            f"{self.base_url}{path}", data=data, headers=request_headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", "replace")
            payload = json_or_text(raw)
            message = extract_error(payload) or f"HTTP {exc.code}"
            if (
                exc.code == 401
                and auth
                and self.password
                and not self.token
                and _auth_retry
            ):
                self.login(force=True)
                return self.request(
                    method, path, body=body, headers=headers, auth=auth, _auth_retry=False
                )
            raise ApiError(exc.code, message, payload) from None
        except urllib.error.URLError as exc:
            die(f"无法连接 {self.base_url}：{exc.reason}")
        return json_or_text(raw)

    def get(self, path: str):
        return self.request("GET", path)


def api_error_text(exc: ApiError) -> str:
    if exc.status == 401:
        return (
            "认证失败（401）：BLOG_API_TOKEN 无效，或 BLOG_ADMIN_PASSWORD 登录失败。"
            "请确认 token 与服务端 API_TOKEN 一致，或管理员密码正确。"
        )
    if exc.status == 409:
        version = ""
        if isinstance(exc.payload, dict) and exc.payload.get("version"):
            version = f"；当前版本 {exc.payload['version']}"
        return f"版本冲突（409）：{exc.message}{version}。重新读取后重试，或加 --force。"
    if exc.status == 404:
        return f"记录不存在（404）：{exc.message}"
    return f"接口错误（{exc.status}）：{exc.message}"


def try_get(api: Api, path: str):
    try:
        return api.get(path)
    except ApiError as exc:
        if exc.status == 404:
            return None
        raise


def patch_entity(api: Api, path: str, wrapper: str, patch: dict, args, base_version: str | None = None, retry_conflict: bool = True) -> dict:
    """局部更新。base_version 传入「读数组时拿到的版本」以保住乐观锁语义。

    retry_conflict=False 用于数组读改写：409 时不能用旧数组重试，否则会覆盖
    别人刚写入的内容；此时让用户重跑命令，重新读取最新数据。
    """
    version = args.if_match or base_version
    if not version and not args.force:
        version = (api.get(path) or {}).get("version")
    headers = {"If-Match": version} if version else {}
    suffix = "?dryRun=1" if args.dry_run else ""
    try:
        return api.request("PATCH", path + suffix, {wrapper: patch}, headers) or {}
    except ApiError as exc:
        if exc.status != 409 or args.force:
            raise
        if not retry_conflict:
            die(f"{api_error_text(exc)} 这条命令改的是数组字段，已停止以免覆盖；请重新执行。", 2)
        current = api.get(path) or {}
        headers = {"If-Match": current.get("version")} if current.get("version") else {}
        return api.request("PATCH", path + suffix, {wrapper: patch}, headers) or {}


def mutate_layout(api: Api, args, change) -> tuple[dict, dict]:
    """读取 layout → change(layout, games) → PUT；409 时重读重算一次。"""
    path = "/api/game-layout"
    for attempt in range(2):
        record = api.get(path) or {}
        layout = record.get("layout") or {}
        layout = {
            "shelf": list(layout.get("shelf") or []),
            "featured": list(layout.get("featured") or []),
        }
        games = (api.get("/api/games") or {}).get("games") or []
        change(layout, games)
        headers = {}
        if not args.force and record.get("version"):
            headers["If-Match"] = record["version"]
        suffix = "?dryRun=1" if args.dry_run else ""
        try:
            data = api.request("PUT", path + suffix, {"layout": layout}, headers) or {}
            return data, layout
        except ApiError as exc:
            if exc.status == 409 and attempt == 0 and not args.force:
                continue
            raise
    raise AssertionError("unreachable")


# --------------------------------------------------------------------------- #
# 展示
# --------------------------------------------------------------------------- #

def game_url(base: str, slug: str) -> str:
    return f"{base}/games/{slug}/"


def post_url(base: str, slug: str) -> str:
    return f"{base}/blog/{slug}/"


def describe_field(key: str, game: dict) -> str:
    if key == "rating":
        if game.get("rating") is None:
            return "评分 未评分"
        return f"评分 {fmt_rating(game.get('rating'))}/10"
    if key == "myReview":
        review = game.get("myReview") or ""
        return f"评价 {len(review)} 字" if review else "评价 已清除"
    if key == "links":
        return f"外链 {len(game.get('links') or [])} 条"
    if key == "timeline":
        return f"版本记录 {len(game.get('timeline') or [])} 条"
    if key == "draft":
        return "状态 草稿" if game.get("draft") else "状态 已发布"
    if key == "scores":
        return "媒体评分 " + " / ".join(
            f"{s.get('source')} {s.get('score')}" for s in (game.get("scores") or [])
        ) if game.get("scores") else "媒体评分 空"
    value = game.get(key)
    if isinstance(value, list):
        value = " / ".join(map(str, value))
    if value in (None, ""):
        value = "空"
    return f"{FIELD_LABELS.get(key, key)} {value}"


def print_game(game: dict, base: str) -> None:
    print(f"《{game.get('title')}》{ '  [草稿]' if game.get('draft') else ''}")
    print(f"  slug: {game.get('slug')}")
    print(f"  评分: {fmt_rating(game.get('rating'))}/10")
    if game.get("myReview"):
        print(f"  评价: {game.get('myReview')}")
    facts = []
    for key, label in (
        ("developer", "开发商"),
        ("publisher", "发行商"),
        ("releaseDate", "发售日期"),
        ("addedAt", "加入日期"),
        ("officialUrl", "官网"),
    ):
        if game.get(key):
            facts.append(f"{label} {game[key]}")
    for key, label in (("platforms", "平台"), ("genres", "类型")):
        if game.get(key):
            facts.append(f"{label} {' / '.join(game[key])}")
    if facts:
        print("  " + "；".join(facts))
    if game.get("summary"):
        print(f"  简介: {game.get('summary')}")
    if game.get("scores"):
        print("  媒体评分: " + " / ".join(f"{s.get('source')} {s.get('score')}" for s in game["scores"]))
    links = game.get("links") or []
    if links:
        print(f"  外链（{len(links)}）:")
        for link in links:
            extra = []
            if link.get("note"):
                extra.append(link["note"])
            if link.get("date"):
                extra.append(link["date"])
            tail = f"（{'；'.join(extra)}）" if extra else ""
            print(f"    [{link.get('type') == 'video' and '视频' or '文章'}] {link.get('title')} — {link.get('url')}{tail}")
    timeline = game.get("timeline") or []
    if timeline:
        print(f"  版本记录（{len(timeline)}）:")
        for item in sorted(timeline, key=lambda x: x.get("date") or "", reverse=True):
            print(f"    {item.get('version')}  {item.get('date')}  {item.get('summary')}")
    print(f"  链接: {game_url(base, game.get('slug', ''))}")


def print_post(post: dict, base: str, with_body: bool = False) -> None:
    status = "草稿" if post.get("draft") else "已发布"
    print(f"《{post.get('title')}》  [{status}]")
    print(f"  slug: {post.get('slug')}")
    print(f"  日期: {post.get('date')}    标签: {' / '.join(post.get('tags') or []) or '—'}")
    print(f"  描述: {post.get('description') or '—'}")
    print(f"  链接: {post_url(base, post.get('slug', ''))}")
    body = post.get("body") or ""
    print(f"  正文: {len(body)} 字")
    if with_body and body:
        print("\n" + "─" * 40 + "\n")
        print(body)


# --------------------------------------------------------------------------- #
# 文章
# --------------------------------------------------------------------------- #

def cmd_posts_list(api: Api, args) -> int:
    query = urllib.parse.urlencode({"full": "1" if args.full else "", "q": args.q or ""})
    data = api.get(f"/api/posts?{query}") or {}
    if args.json:
        print_json(data)
        return 0
    posts = data.get("posts") or []
    if not posts:
        print("没有文章。")
        return 0
    for post in posts:
        flags = "  [草稿]" if post.get("draft") else ""
        print(f"{post.get('slug')}\t{post.get('date', '')}\t{post.get('title')}{flags}")
    return 0


def cmd_posts_get(api: Api, args) -> int:
    slug = check_slug(args.slug)
    data = api.get(f"/api/posts/{urllib.parse.quote(slug)}") or {}
    if args.json:
        print_json(data)
        return 0
    print_post(data.get("post") or {}, api.base_url, with_body=True)
    return 0


def cmd_posts_tags(api: Api, args) -> int:
    data = api.get("/api/posts?full=1") or {}
    counts: dict[str, int] = {}
    for post in data.get("posts") or []:
        for tag in post.get("tags") or []:
            counts[tag] = counts.get(tag, 0) + 1
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    if args.json:
        print_json([{"tag": tag, "count": count} for tag, count in ordered])
        return 0
    if not ordered:
        print("还没有标签。")
        return 0
    for tag, count in ordered:
        print(f"{tag}\t{count}")
    return 0


def split_frontmatter(text: str) -> tuple[dict, str]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.startswith("---"):
        return {}, text
    lines = text.split("\n")
    if lines[0].strip() != "---":
        return {}, text
    end = None
    for index in range(1, len(lines)):
        if lines[index].strip() in {"---", "..."}:
            end = index
            break
    if end is None:
        return {}, text

    meta: dict = {}
    current_key = None
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[:1] in {" ", "\t"}:
            item = line.strip()
            if current_key and item.startswith("- "):
                if not isinstance(meta.get(current_key), list):
                    meta[current_key] = [] if not meta.get(current_key) else [meta[current_key]]
                meta[current_key].append(item[2:].strip().strip("'\""))
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key, value = key.strip(), value.strip()
        current_key = key
        if not value:
            meta[key] = []
        elif value.startswith("[") and value.endswith("]"):
            meta[key] = [part.strip().strip("'\"") for part in value[1:-1].split(",") if part.strip()]
        else:
            meta[key] = value.strip("'\"")
    return meta, "\n".join(lines[end + 1:]).lstrip("\n")


def meta_text(meta: dict, key: str) -> str:
    """frontmatter 里空值会被解析成 []；标题/日期这类标量统一成字符串。"""
    value = meta.get(key)
    if isinstance(value, list):
        value = value[0] if value else ""
    return str(value or "").strip()


def split_leading_h1(text: str) -> tuple[str | None, str]:
    lines = text.split("\n")
    index = 0
    while index < len(lines) and not lines[index].strip():
        index += 1
    if index >= len(lines):
        return None, text.strip("\n")
    match = re.match(r"^#\s+(.+?)\s*$", lines[index])
    if not match:
        return None, text.strip("\n")
    title = match.group(1).strip()
    rest = lines[:index] + lines[index + 1:]
    while index < len(rest) and not rest[index].strip():
        rest.pop(index)
    return title, "\n".join(rest).strip("\n")


def derive_slug(title: str) -> str:
    slug = title.lower()
    slug = re.sub(r"[^a-z0-9]+", "-", slug).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    return slug[:80].strip("-")


def derive_description(body: str) -> str:
    for raw in body.split("\n"):
        line = raw.strip()
        if not line or line.startswith(("#", "- ", "* ", ">", "```", "|", "![", "<")):
            continue
        text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", line)
        text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
        text = re.sub(r"[*_`~]", "", text).strip()
        if not text:
            continue
        first = re.split(r"(?<=[。！？.!?])\s*", text)[0].strip()
        text = first if len(first) >= 20 else text
        if len(text) > 120:
            text = text[:119].rstrip() + "…"
        return text
    return ""


def truthy(value) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def publish_post(api: Api, args, slug: str, post: dict) -> int:
    existing = try_get(api, f"/api/posts/{urllib.parse.quote(slug)}")
    if existing:
        die(
            f"slug「{slug}」已存在，未发布。换一个 --slug，"
            f"或先用 posts get {slug} 确认后走 posts update。",
            2,
        )
    suffix = "?dryRun=1" if args.dry_run else ""
    data = api.request("POST", f"/api/posts{suffix}", {"slug": slug, "post": post}) or {}
    if args.json:
        print_json(data)
        return 0
    if args.dry_run:
        print(f"dry-run 校验通过：未写入。slug={slug}《{post['title']}》")
        return 0
    print(f"已发布《{post['title']}》")
    print(f"  slug: {slug}")
    print(f"  日期: {post['date']}    标签: {' / '.join(post['tags']) or '—'}")
    print(f"  状态: {'草稿（公开页面不可见）' if post['draft'] else '已发布'}")
    print(f"  链接: {post_url(api.base_url, slug)}")
    return 0


def cmd_posts_publish(api: Api, args) -> int:
    if args.text is not None:
        raw = args.text
        source = "命令行文本"
    else:
        path = args.file
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                raw = handle.read()
        except OSError as exc:
            die(f"读不到文件 {path}: {exc}", 2)
        source = path
    if not raw.strip():
        die(f"{source} 是空内容", 2)

    meta, text = split_frontmatter(raw)
    h1, body_without_h1 = split_leading_h1(text)
    body = text.strip("\n") if args.keep_h1 else body_without_h1

    title = (args.title or meta_text(meta, "title") or h1 or "").strip()
    if not title:
        die("缺少标题：用 --title 指定，或在正文开头写一行 `# 标题`", 2)
    if args.title and h1 and not args.keep_h1 and h1 != args.title:
        print(f"提示: 正文开头的 H1「{h1}」与 --title 不一致，已按 --title 处理并移除 H1。", file=sys.stderr)

    slug = (args.slug or meta_text(meta, "slug") or derive_slug(title)).strip()
    if not slug:
        die("无法从中文标题自动生成 slug，请用 --slug 指定（小写英文 / 数字 / 连字符）", 2)
    slug = check_slug(slug)

    date = check_date(args.date or meta_text(meta, "date") or today())
    tags = normalize_tags(args.tags if args.tags is not None else meta.get("tags"))

    description = args.description
    if description is None:
        description = meta_text(meta, "description") or derive_description(body)
    description = " ".join(str(description).split())

    if args.draft:
        draft = True
    elif args.publish:
        draft = False
    else:
        draft = truthy(meta.get("draft"))

    if not body.strip():
        die("正文为空：检查源文本，或是否误把全部内容写成了 frontmatter / H1", 2)

    post = {
        "title": title,
        "date": date,
        "description": description,
        "tags": tags,
        "draft": draft,
        "body": body,
    }
    return publish_post(api, args, slug, post)


def cmd_posts_create(api: Api, args) -> int:
    data = load_json_file(args.file)
    if isinstance(data.get("post"), dict):
        slug = check_slug(str(data.get("slug") or ""))
        post = data["post"]
    else:
        slug = check_slug(str(data.pop("slug", "")))
        post = data
    suffix = "?dryRun=1" if args.dry_run else ""
    result = api.request("POST", f"/api/posts{suffix}", {"slug": slug, "post": post}) or {}
    if args.json:
        print_json(result)
    elif args.dry_run:
        print(f"dry-run 校验通过：未写入。slug={slug}")
    else:
        print(f"已创建文章 {slug}，链接: {post_url(api.base_url, slug)}")
    return 0


def cmd_posts_update(api: Api, args) -> int:
    slug = check_slug(args.slug)
    patch = load_json_file(args.file)
    if isinstance(patch.get("post"), dict):
        patch = patch["post"]
    if not patch:
        die("没有要更新的字段", 2)
    result = patch_entity(api, f"/api/posts/{urllib.parse.quote(slug)}", "post", patch, args)
    if args.json:
        print_json(result)
    elif args.dry_run:
        print(f"dry-run 校验通过：未写入。{slug}")
    else:
        print(f"已更新文章 {slug}，链接: {post_url(api.base_url, slug)}")
    return 0


def cmd_posts_delete(api: Api, args) -> int:
    slug = check_slug(args.slug)
    path = f"/api/posts/{urllib.parse.quote(slug)}"
    version = args.if_match
    if not version and not args.force:
        version = (api.get(path) or {}).get("version")
    headers = {"If-Match": version} if version else {}
    suffix = "?dryRun=1" if args.dry_run else ""
    result = api.request("DELETE", path + suffix, headers=headers) or {}
    if args.json:
        print_json(result)
    elif args.dry_run:
        print(f"dry-run 校验通过：将删除 {slug}，未写入。")
    else:
        print(f"已删除文章 {slug}")
    return 0


# --------------------------------------------------------------------------- #
# 游戏
# --------------------------------------------------------------------------- #

def cmd_games_list(api: Api, args) -> int:
    query = urllib.parse.urlencode({"q": args.q or ""})
    data = api.get(f"/api/games?{query}") or {}
    if args.json:
        print_json(data)
        return 0
    games = data.get("games") or []
    if not games:
        print("书架为空。")
        return 0
    for game in games:
        flags = "  [草稿]" if game.get("draft") else ""
        rating = fmt_rating(game.get("rating")) if game.get("rating") is not None else "—"
        print(f"{game.get('slug')}\t{rating}\t{game.get('title')}{flags}")
    return 0


def cmd_games_get(api: Api, args) -> int:
    slug = check_slug(args.slug)
    data = api.get(f"/api/games/{urllib.parse.quote(slug)}") or {}
    if args.json:
        print_json(data)
    else:
        print_game(data.get("game") or {}, api.base_url)
    return 0


def game_payload_from_args(args) -> dict:
    game = {
        "title": (args.title or "").strip(),
        "cover": check_url(args.cover, "封面 URL"),
        "addedAt": check_date(args.added_at or today()),
        "platforms": split_list(args.platforms),
        "genres": split_list(args.genres),
        "relatedPosts": split_list(args.related_posts),
        "scores": parse_scores(args.scores) if args.scores else [],
        "links": [],
        "timeline": [],
        "draft": bool(args.draft),
    }
    if not game["title"]:
        die("标题必填（--title）", 2)
    optional = {
        "originalTitle": args.original_title,
        "summary": args.summary,
        "developer": args.developer,
        "publisher": args.publisher,
        "officialUrl": check_url(args.official_url, "官网 URL") if args.official_url else None,
        "releaseDate": check_date(args.release_date) if args.release_date else None,
        "myReview": args.review,
    }
    for key, value in optional.items():
        if value:
            game[key] = value
    if args.rating is not None:
        rating = parse_rating(args.rating)
        if rating is not None:
            game["rating"] = rating
    return game


def post_created_game(api: Api, args, slug: str, game: dict, created: bool) -> int:
    suffix = "?dryRun=1" if args.dry_run else ""
    if created:
        result = api.request("POST", f"/api/games{suffix}", {"slug": slug, "game": game}) or {}
    else:
        result = patch_entity(api, f"/api/games/{urllib.parse.quote(slug)}", "game", game, args)
    if args.json:
        print_json(result)
        return 0
    if args.dry_run:
        print(f"dry-run 校验通过：未写入。{slug}")
        return 0
    print(f"{'已新增' if created else '已更新'}《{game.get('title')}》（{slug}）")
    print(f"  链接: {game_url(api.base_url, slug)}")
    return 0


def cmd_games_add(api: Api, args) -> int:
    slug = check_slug(args.slug)
    if try_get(api, f"/api/games/{urllib.parse.quote(slug)}"):
        die(f"slug「{slug}」已存在。改用 games set / games upsert，不要重复新建。", 2)
    return post_created_game(api, args, slug, game_payload_from_args(args), created=True)


def cmd_games_upsert(api: Api, args) -> int:
    data = load_json_file(args.file)
    slug = check_slug(str(data.pop("slug", "")))
    game = data.get("game") if isinstance(data.get("game"), dict) else data
    existing = try_get(api, f"/api/games/{urllib.parse.quote(slug)}")
    return post_created_game(api, args, slug, game, created=existing is None)


def cmd_games_create(api: Api, args) -> int:
    data = load_json_file(args.file)
    if isinstance(data.get("game"), dict):
        slug = check_slug(str(data.get("slug") or ""))
        game = data["game"]
    else:
        slug = check_slug(str(data.pop("slug", "")))
        game = data
    suffix = "?dryRun=1" if args.dry_run else ""
    result = api.request("POST", f"/api/games{suffix}", {"slug": slug, "game": game}) or {}
    if args.json:
        print_json(result)
    elif args.dry_run:
        print(f"dry-run 校验通过：未写入。{slug}")
    else:
        print(f"已创建游戏 {slug}，链接: {game_url(api.base_url, slug)}")
    return 0


def cmd_games_update(api: Api, args) -> int:
    slug = check_slug(args.slug)
    patch = load_json_file(args.file)
    if isinstance(patch.get("game"), dict):
        patch = patch["game"]
    if not patch:
        die("没有要更新的字段", 2)
    result = patch_entity(api, f"/api/games/{urllib.parse.quote(slug)}", "game", patch, args)
    if args.json:
        print_json(result)
        return 0
    if args.dry_run:
        print(f"dry-run 校验通过：未写入。{slug}")
        return 0
    game = (api.get(f"/api/games/{urllib.parse.quote(slug)}") or {}).get("game") or {}
    print(f"已更新《{game.get('title', slug)}》：")
    print("  " + "；".join(describe_field(key, game) for key in patch))
    print(f"  链接: {game_url(api.base_url, slug)}")
    return 0


def game_patch_from_args(args) -> dict:
    patch: dict = {}
    scalar_flags = (
        ("title", "title"),
        ("original_title", "originalTitle"),
        ("cover", "cover"),
        ("summary", "summary"),
        ("developer", "developer"),
        ("publisher", "publisher"),
        ("release_date", "releaseDate"),
        ("added_at", "addedAt"),
        ("official_url", "officialUrl"),
        ("review", "myReview"),
    )
    for attr, key in scalar_flags:
        value = getattr(args, attr, None)
        if value is None:
            continue
        value = value.strip() if isinstance(value, str) else value
        if key in {"title", "cover", "addedAt"} and not value:
            die(f"{FIELD_LABELS[key]}不能为空", 2)
        if key in {"releaseDate", "addedAt"} and value:
            value = check_date(value)
        if key == "cover" and value:
            value = check_url(value, "封面 URL")
        if key == "officialUrl" and value:
            value = check_url(value, "官网 URL")
        patch[key] = value or None
    for attr, key in (
        ("platforms", "platforms"),
        ("genres", "genres"),
        ("related_posts", "relatedPosts"),
    ):
        value = getattr(args, attr, None)
        if value is not None:
            patch[key] = split_list(value)
    if args.scores is not None:
        patch["scores"] = parse_scores(args.scores) if args.scores else []
    if args.rating is not None:
        patch["rating"] = parse_rating(args.rating)
    if args.draft:
        patch["draft"] = True
    elif args.publish:
        patch["draft"] = False
    for raw_key in split_list(args.clear):
        normalized = raw_key.replace("-", "").replace("_", "").lower()
        matches = [key for key in CLEARABLE_GAME_FIELDS if key.lower() == normalized]
        if not matches:
            die(f"--clear 不支持字段「{raw_key}」；可清空：{', '.join(sorted(CLEARABLE_GAME_FIELDS))}", 2)
        patch[matches[0]] = None
    return patch


def cmd_games_set(api: Api, args) -> int:
    slug = check_slug(args.slug)
    patch = game_patch_from_args(args)
    if not patch:
        die("没有要改的字段。用 --title / --rating / --cover 等指定，或改用 games rate / review / add-link。", 2)
    result = patch_entity(api, f"/api/games/{urllib.parse.quote(slug)}", "game", patch, args)
    if args.json:
        print_json(result)
        return 0
    if args.dry_run:
        print(f"dry-run 校验通过：未写入。{slug}")
        return 0
    game = (api.get(f"/api/games/{urllib.parse.quote(slug)}") or {}).get("game") or {}
    print(f"已更新《{game.get('title', slug)}》：")
    print("  " + "；".join(describe_field(key, game) for key in patch))
    print(f"  链接: {game_url(api.base_url, slug)}")
    return 0


def cmd_games_rate(api: Api, args) -> int:
    slug = check_slug(args.slug)
    rating = parse_rating(args.rating)
    result = patch_entity(api, f"/api/games/{urllib.parse.quote(slug)}", "game", {"rating": rating}, args)
    if args.json:
        print_json(result)
        return 0
    if args.dry_run:
        print(f"dry-run 校验通过：未写入。{slug}")
        return 0
    game = (api.get(f"/api/games/{urllib.parse.quote(slug)}") or {}).get("game") or {}
    if rating is None:
        print(f"已清除《{game.get('title', slug)}》的评分。")
    else:
        print(f"已把《{game.get('title', slug)}》的评分设为 {rating:.1f}/10。")
    return 0


def cmd_games_review(api: Api, args) -> int:
    slug = check_slug(args.slug)
    if args.clear:
        text = None
    elif args.file:
        try:
            with open(args.file, "r", encoding="utf-8-sig") as handle:
                text = handle.read().strip()
        except OSError as exc:
            die(f"读不到文件 {args.file}: {exc}", 2)
    else:
        text = (args.text or "").strip()
    if not text and not args.clear:
        die("评价内容为空。用 --text / --file 提供内容，或用 --clear 清除。", 2)
    result = patch_entity(api, f"/api/games/{urllib.parse.quote(slug)}", "game", {"myReview": text or None}, args)
    if args.json:
        print_json(result)
        return 0
    if args.dry_run:
        print(f"dry-run 校验通过：未写入。{slug}")
        return 0
    game = (api.get(f"/api/games/{urllib.parse.quote(slug)}") or {}).get("game") or {}
    if text:
        print(f"已更新《{game.get('title', slug)}》的评价（{len(text)} 字）。")
    else:
        print(f"已清除《{game.get('title', slug)}》的评价。")
    return 0


def cmd_games_add_link(api: Api, args) -> int:
    slug = check_slug(args.slug)
    path = f"/api/games/{urllib.parse.quote(slug)}"
    payload = api.get(path) or {}
    game = payload.get("game") or {}
    links = list(game.get("links") or [])
    url = check_url(args.url, "外链 URL")
    entry = {"title": args.title.strip(), "url": url, "type": args.type}
    if not entry["title"]:
        die("外链标题必填（--title）", 2)
    if args.note:
        entry["note"] = args.note.strip()
    if args.date:
        entry["date"] = check_date(args.date)

    index = next(
        (i for i, item in enumerate(links) if (item.get("url") or "").rstrip("/") == url.rstrip("/")),
        None,
    )
    if index is None:
        links.append(entry)
        action = "新增"
    else:
        links[index] = {**links[index], **entry}
        action = "更新"
    result = patch_entity(api, path, "game", {"links": links}, args, base_version=payload.get("version"), retry_conflict=False)
    if args.json:
        print_json(result)
        return 0
    if args.dry_run:
        print(f"dry-run 校验通过：未写入。{slug}")
        return 0
    print(f"已{action}《{game.get('title', slug)}》的外链：{entry['title']}（{entry['type']}）")
    print(f"  当前共 {len(links)} 条；链接: {game_url(api.base_url, slug)}")
    return 0


def cmd_games_remove_link(api: Api, args) -> int:
    slug = check_slug(args.slug)
    path = f"/api/games/{urllib.parse.quote(slug)}"
    payload = api.get(path) or {}
    game = payload.get("game") or {}
    links = list(game.get("links") or [])
    if not links:
        die(f"《{game.get('title', slug)}》没有外链可删。", 2)
    if args.index is not None:
        index = args.index - 1
        if not 0 <= index < len(links):
            die(f"--index 超出范围：当前 1–{len(links)}", 2)
    else:
        url = (args.url or "").rstrip("/")
        index = next(
            (i for i, item in enumerate(links) if (item.get("url") or "").rstrip("/") == url),
            None,
        )
        if index is None:
            die("没有找到这个 URL。当前外链：\n" + "\n".join(f"  {i + 1}. {x.get('url')}" for i, x in enumerate(links)), 2)
    removed = links.pop(index)
    result = patch_entity(api, path, "game", {"links": links}, args, base_version=payload.get("version"), retry_conflict=False)
    if args.json:
        print_json(result)
        return 0
    if args.dry_run:
        print(f"dry-run 校验通过：未写入。{slug}")
        return 0
    print(f"已从《{game.get('title', slug)}》移除外链：{removed.get('title')}（{removed.get('url')}）")
    print(f"  当前剩 {len(links)} 条")
    return 0


def cmd_games_add_timeline(api: Api, args) -> int:
    slug = check_slug(args.slug)
    path = f"/api/games/{urllib.parse.quote(slug)}"
    payload = api.get(path) or {}
    game = payload.get("game") or {}
    timeline = list(game.get("timeline") or [])
    entry = {
        "version": args.version.strip(),
        "date": check_date(args.date),
        "summary": args.summary.strip(),
    }
    if not entry["version"] or not entry["summary"]:
        die("版本号和更新内容必填（--version / --summary）", 2)
    if args.url:
        entry["url"] = check_url(args.url, "更新日志 URL")
    index = next(
        (i for i, item in enumerate(timeline) if (item.get("version") or "").lower() == entry["version"].lower()),
        None,
    )
    if index is None:
        timeline.append(entry)
        action = "新增"
    else:
        timeline[index] = {**timeline[index], **entry}
        action = "更新"
    timeline.sort(key=lambda item: item.get("date") or "", reverse=True)
    result = patch_entity(api, path, "game", {"timeline": timeline}, args, base_version=payload.get("version"), retry_conflict=False)
    if args.json:
        print_json(result)
        return 0
    if args.dry_run:
        print(f"dry-run 校验通过：未写入。{slug}")
        return 0
    print(f"已{action}《{game.get('title', slug)}》的版本记录：{entry['version']}（{entry['date']}）")
    print(f"  当前共 {len(timeline)} 条")
    return 0


def cmd_games_remove_timeline(api: Api, args) -> int:
    slug = check_slug(args.slug)
    path = f"/api/games/{urllib.parse.quote(slug)}"
    payload = api.get(path) or {}
    game = payload.get("game") or {}
    timeline = list(game.get("timeline") or [])
    if not timeline:
        die(f"《{game.get('title', slug)}》没有版本记录可删。", 2)
    if args.index is not None:
        index = args.index - 1
        if not 0 <= index < len(timeline):
            die(f"--index 超出范围：当前 1–{len(timeline)}", 2)
    else:
        index = next(
            (i for i, item in enumerate(timeline) if (item.get("version") or "").lower() == (args.version or "").lower()),
            None,
        )
        if index is None:
            die(
                "没有找到这个版本号。当前记录：\n"
                + "\n".join(f"  {i + 1}. {x.get('version')} {x.get('date')}" for i, x in enumerate(timeline)),
                2,
            )
    removed = timeline.pop(index)
    result = patch_entity(api, path, "game", {"timeline": timeline}, args, base_version=payload.get("version"), retry_conflict=False)
    if args.json:
        print_json(result)
        return 0
    if args.dry_run:
        print(f"dry-run 校验通过：未写入。{slug}")
        return 0
    print(f"已从《{game.get('title', slug)}》移除版本记录：{removed.get('version')}（{removed.get('date')}）")
    return 0


def cmd_games_delete(api: Api, args) -> int:
    slug = check_slug(args.slug)
    path = f"/api/games/{urllib.parse.quote(slug)}"
    version = args.if_match
    if not version and not args.force:
        version = (api.get(path) or {}).get("version")
    headers = {"If-Match": version} if version else {}
    suffix = "?dryRun=1" if args.dry_run else ""
    result = api.request("DELETE", path + suffix, headers=headers) or {}
    if args.json:
        print_json(result)
    elif args.dry_run:
        print(f"dry-run 校验通过：将删除 {slug}，未写入。")
    else:
        print(f"已删除游戏 {slug}")
    return 0


# --------------------------------------------------------------------------- #
# 书架布局
# --------------------------------------------------------------------------- #

def full_shelf(layout: dict, games: list[dict]) -> list[str]:
    shelf = list(dict.fromkeys(layout.get("shelf") or []))
    known = set(shelf)
    for game in games:
        slug = game.get("slug")
        if slug and slug not in known:
            shelf.append(slug)
            known.add(slug)
    return shelf


def cmd_layout_get(api: Api, args) -> int:
    data = api.get("/api/game-layout") or {}
    if args.json:
        print_json(data)
        return 0
    layout = data.get("layout") or {}
    games = (api.get("/api/games") or {}).get("games") or []
    titles = {game.get("slug"): game.get("title") for game in games}
    shelf = full_shelf(layout, games)
    featured = layout.get("featured") or []
    print(f"书架顺序（{len(shelf)}）：")
    if not shelf:
        print("  未配置，按最近更新排序。")
    for index, slug in enumerate(shelf, 1):
        if slug not in titles:
            print(f"  {index}. {slug}（记录已不存在）")
        else:
            print(f"  {index}. {titles[slug]}（{slug}）")
    print("首页近期游戏：" + (" / ".join(titles.get(slug, slug) for slug in featured) or "未配置（回退到最近更新 4 个）"))
    return 0


def cmd_layout_set(api: Api, args) -> int:
    data = load_json_file(args.file)
    layout = data.get("layout") if isinstance(data.get("layout"), dict) else data
    if "shelf" not in layout or "featured" not in layout:
        die("layout 文件必须同时包含 shelf 和 featured（数组），避免误清空", 2)
    layout = {"shelf": layout["shelf"], "featured": layout["featured"]}
    result, _ = mutate_layout(api, args, lambda current, _games: current.update(layout))
    if args.json:
        print_json(result)
    elif args.dry_run:
        print("dry-run 校验通过：未写入。")
    else:
        print("已更新书架布局。")
    return 0


def cmd_layout_featured(api: Api, args) -> int:
    slug = check_slug(args.slug)
    add = args.action == "add-featured"

    def change(layout: dict, games: list[dict]) -> None:
        titles = {game.get("slug"): game.get("title") for game in games}
        if slug not in titles:
            die(f"游戏「{slug}」不存在。", 2)
        game = next(item for item in games if item.get("slug") == slug)
        shelf = full_shelf(layout, games)
        featured = layout.get("featured") or []
        if add:
            if game.get("draft"):
                die(f"《{game.get('title')}》是草稿，不能放在首页。", 2)
            if slug not in featured and len(featured) >= 4:
                die(
                    "首页近期游戏最多 4 个，当前已满："
                    + " / ".join(titles.get(item, item) for item in featured)
                    + "。先移除一个再添加。",
                    2,
                )
            if slug not in featured:
                featured.append(slug)
        else:
            if slug in featured:
                featured.remove(slug)
        layout["shelf"] = shelf
        layout["featured"] = featured

    result, _ = mutate_layout(api, args, change)
    if args.json:
        print_json(result)
    elif args.dry_run:
        print("dry-run 校验通过：未写入。")
    else:
        print(("已把" if add else "已从首页移除") + f" {slug}" + (" 加入首页近期游戏。" if add else "。"))
    return 0


def cmd_layout_move(api: Api, args) -> int:
    slug = check_slug(args.slug)

    def change(layout: dict, games: list[dict]) -> None:
        titles = {game.get("slug"): game.get("title") for game in games}
        if slug not in titles:
            die(f"游戏「{slug}」不存在。", 2)
        shelf = full_shelf(layout, games)
        shelf.remove(slug)
        if args.top:
            position = 0
        elif args.bottom:
            position = len(shelf)
        elif args.before:
            target = check_slug(args.before)
            if target not in shelf:
                die(f"--before 的游戏「{target}」不在书架里。", 2)
            position = shelf.index(target)
        elif args.after:
            target = check_slug(args.after)
            if target not in shelf:
                die(f"--after 的游戏「{target}」不在书架里。", 2)
            position = shelf.index(target) + 1
        else:
            position = max(0, min(args.position - 1, len(shelf)))
        shelf.insert(position, slug)
        layout["shelf"] = shelf

    result, layout = mutate_layout(api, args, change)
    if args.json:
        print_json(result)
        return 0
    if args.dry_run:
        print("dry-run 校验通过：未写入。")
        return 0
    games = (api.get("/api/games") or {}).get("games") or []
    titles = {game.get("slug"): game.get("title") for game in games}
    position = (layout.get("shelf") or []).index(slug) + 1
    print(f"已把《{titles.get(slug, slug)}》移到书架第 {position} 位。")
    return 0


# --------------------------------------------------------------------------- #
# 接口说明
# --------------------------------------------------------------------------- #

def cmd_schema(api: Api, args) -> int:
    data = api.request("GET", "/api/schema", auth=False) or {}
    if args.json:
        print_json(data)
        return 0
    print(f"API schema v{data.get('version')}")
    print("资源: " + " / ".join((data.get("resources") or {}).keys()))
    print("认证: " + str((data.get("auth") or {}).get("script", "")))
    print("约定: " + str((data.get("conventions") or {}).get("version", "")))
    print("CLI: " + str(data.get("cli", "")))
    return 0


# --------------------------------------------------------------------------- #
# argparse
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--base-url", default=os.environ.get("BLOG_BASE_URL") or DEFAULT_BASE,
                        help="站点地址，默认 https://hallowmuyi.space（或 BLOG_BASE_URL）")
    common.add_argument("--token", default=env_or_user("BLOG_API_TOKEN"),
                        help="管理 token，默认读 BLOG_API_TOKEN")
    common.add_argument("--password", default=env_or_user("BLOG_ADMIN_PASSWORD"),
                        help="管理员密码；没有 token 时用它登录后台（默认读 BLOG_ADMIN_PASSWORD）")
    common.add_argument("--json", action="store_true", help="输出原始 JSON")
    common.add_argument("--dry-run", action="store_true", help="只校验不落库")
    common.add_argument("--force", action="store_true", help="跳过 If-Match 乐观锁")
    common.add_argument("--if-match", help="手动指定版本号")
    common.add_argument("--timeout", type=float, default=30, help="HTTP 超时秒数，默认 30")

    parser = argparse.ArgumentParser(
        description="hallowmuyi.space 博客内容维护 CLI（文章发布 + 游戏书架）",
        epilog="设置 BLOG_API_TOKEN，或用 BLOG_ADMIN_PASSWORD 登录；详见 SKILL.md 与 references/api-contract.md。",
    )
    sub = parser.add_subparsers(dest="resource", required=True)

    # posts
    posts = sub.add_parser("posts", help="文章：列表 / 读取 / 发布 / 更新 / 删除")
    posts_sub = posts.add_subparsers(dest="action", required=True)
    p = posts_sub.add_parser("list", parents=[common], help="文章列表")
    p.add_argument("--q", help="关键词")
    p.add_argument("--full", action="store_true", help="带正文（PATCH 前读取完整文章时有用）")
    p.set_defaults(func=cmd_posts_list)

    p = posts_sub.add_parser("get", parents=[common], help="读取一篇文章")
    p.add_argument("slug")
    p.set_defaults(func=cmd_posts_get)

    p = posts_sub.add_parser("tags", parents=[common], help="统计现有标签")
    p.set_defaults(func=cmd_posts_tags)

    p = posts_sub.add_parser("publish", parents=[common], help="把 Markdown 文件/文本整理成文章并发布")
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", help="Markdown / 纯文本文件")
    source.add_argument("--text", help="直接提供正文（可含 frontmatter；长文建议 --file）")
    p.add_argument("--title")
    p.add_argument("--slug", help="小写英文 / 数字 / 连字符；中文标题必须显式给")
    p.add_argument("--date", help="YYYY-MM-DD，默认今天（北京时间）")
    p.add_argument("--description", help="列表与 SEO 描述；不给则从正文提取")
    p.add_argument("--tags", help="逗号分隔，例如 随笔,技术")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--draft", action="store_true", help="存草稿，不公开")
    group.add_argument("--publish", action="store_true", help="明确发布（默认）")
    p.add_argument("--keep-h1", action="store_true", help="保留正文开头的 H1（默认移除，避免与标题重复）")
    p.set_defaults(func=cmd_posts_publish)

    p = posts_sub.add_parser("create", parents=[common], help="用 JSON 文件新建文章")
    p.add_argument("--file", required=True, help='JSON：{"slug": "...", "title": "...", "body": "..."}')
    p.set_defaults(func=cmd_posts_create)

    p = posts_sub.add_parser("update", parents=[common], help="局部更新文章")
    p.add_argument("slug")
    p.add_argument("--file", required=True, help="只含要改字段的 JSON")
    p.set_defaults(func=cmd_posts_update)

    p = posts_sub.add_parser("delete", parents=[common], help="删除文章")
    p.add_argument("slug")
    p.set_defaults(func=cmd_posts_delete)

    # games
    games = sub.add_parser("games", help="游戏书架：新增 / 读取 / 改评分 / 外链 / 版本记录")
    games_sub = games.add_subparsers(dest="action", required=True)

    p = games_sub.add_parser("list", parents=[common], help="游戏列表")
    p.add_argument("--q", help="关键词")
    p.set_defaults(func=cmd_games_list)

    p = games_sub.add_parser("get", parents=[common], help="读取一个游戏")
    p.add_argument("slug")
    p.set_defaults(func=cmd_games_get)

    p = games_sub.add_parser("add", parents=[common], help="新增游戏（常用字段一次填完）")
    p.add_argument("--slug", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--cover", required=True, help="封面绝对 URL，建议 3:4 竖版")
    p.add_argument("--original-title")
    p.add_argument("--summary")
    p.add_argument("--developer")
    p.add_argument("--publisher")
    p.add_argument("--release-date", help="YYYY-MM-DD")
    p.add_argument("--added-at", help="YYYY-MM-DD，默认今天")
    p.add_argument("--platforms", help="逗号分隔，例如 PC,PS5")
    p.add_argument("--genres", help="逗号分隔，例如 动作,RPG")
    p.add_argument("--official-url")
    p.add_argument("--scores", help="媒体评分，例如 IGN=9.0/10,Metacritic=88")
    p.add_argument("--related-posts", help="关联文章 slug，逗号分隔")
    p.add_argument("--rating", help="我的评分 0–10，最多一位小数")
    p.add_argument("--review", help="我的评价短评")
    p.add_argument("--draft", action="store_true", help="草稿：不公开")
    p.set_defaults(func=cmd_games_add)

    p = games_sub.add_parser("set", parents=[common], help="改游戏字段（含评分 / 封面 / 厂商等）")
    p.add_argument("slug")
    p.add_argument("--title")
    p.add_argument("--original-title")
    p.add_argument("--cover")
    p.add_argument("--summary")
    p.add_argument("--developer")
    p.add_argument("--publisher")
    p.add_argument("--release-date")
    p.add_argument("--added-at")
    p.add_argument("--official-url")
    p.add_argument("--platforms")
    p.add_argument("--genres")
    p.add_argument("--scores")
    p.add_argument("--related-posts")
    p.add_argument("--rating")
    p.add_argument("--review")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--draft", action="store_true")
    group.add_argument("--publish", action="store_true")
    p.add_argument("--clear", default="", help="清空可选字段，逗号分隔，例如 summary,official-url,rating")
    p.set_defaults(func=cmd_games_set)

    p = games_sub.add_parser("rate", parents=[common], help="设置或清除我的评分")
    p.add_argument("slug")
    p.add_argument("rating", help="0–10，最多一位小数；传 clear 清除")
    p.set_defaults(func=cmd_games_rate)

    p = games_sub.add_parser("review", parents=[common], help="设置或清除我的评价")
    p.add_argument("slug")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--text", help="评价正文（可含换行）")
    group.add_argument("--file", help="从文件读取评价正文")
    group.add_argument("--clear", action="store_true", help="清除评价")
    p.set_defaults(func=cmd_games_review)

    p = games_sub.add_parser("add-link", parents=[common], help="新增 / 更新外部链接")
    p.add_argument("slug")
    p.add_argument("--title", required=True)
    p.add_argument("--url", required=True)
    p.add_argument("--type", choices=["article", "video"], default="article")
    p.add_argument("--note")
    p.add_argument("--date")
    p.set_defaults(func=cmd_games_add_link)

    p = games_sub.add_parser("remove-link", parents=[common], help="移除外部链接")
    p.add_argument("slug")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--url")
    group.add_argument("--index", type=int, help="从 1 开始的序号")
    p.set_defaults(func=cmd_games_remove_link)

    p = games_sub.add_parser("add-timeline", parents=[common], help="新增 / 更新版本记录")
    p.add_argument("slug")
    p.add_argument("--version", required=True)
    p.add_argument("--date", required=True)
    p.add_argument("--summary", required=True)
    p.add_argument("--url", help="更新日志 URL")
    p.set_defaults(func=cmd_games_add_timeline)

    p = games_sub.add_parser("remove-timeline", parents=[common], help="移除版本记录")
    p.add_argument("slug")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--version")
    group.add_argument("--index", type=int, help="从 1 开始的序号")
    p.set_defaults(func=cmd_games_remove_timeline)

    p = games_sub.add_parser("create", parents=[common], help="用 JSON 文件新建游戏")
    p.add_argument("--file", required=True)
    p.set_defaults(func=cmd_games_create)

    p = games_sub.add_parser("update", parents=[common], help="用 JSON 局部更新游戏")
    p.add_argument("slug")
    p.add_argument("--file", required=True)
    p.set_defaults(func=cmd_games_update)

    p = games_sub.add_parser("upsert", parents=[common], help="JSON 存在则更新，不存在则新建")
    p.add_argument("--file", required=True)
    p.set_defaults(func=cmd_games_upsert)

    p = games_sub.add_parser("delete", parents=[common], help="删除游戏")
    p.add_argument("slug")
    p.set_defaults(func=cmd_games_delete)

    # layout
    layout = sub.add_parser("layout", help="书架顺序与首页近期游戏")
    layout_sub = layout.add_subparsers(dest="action", required=True)

    p = layout_sub.add_parser("get", parents=[common], help="查看当前布局")
    p.set_defaults(func=cmd_layout_get)

    p = layout_sub.add_parser("set", parents=[common], help="用 JSON 整体替换布局")
    p.add_argument("--file", required=True, help='JSON：{"shelf": [...], "featured": [...]}')
    p.set_defaults(func=cmd_layout_set)

    p = layout_sub.add_parser("add-featured", parents=[common], help="加入首页近期游戏（最多 4 个）")
    p.add_argument("slug")
    p.set_defaults(func=cmd_layout_featured, action="add-featured")

    p = layout_sub.add_parser("remove-featured", parents=[common], help="移出首页近期游戏")
    p.add_argument("slug")
    p.set_defaults(func=cmd_layout_featured, action="remove-featured")

    p = layout_sub.add_parser("move", parents=[common], help="调整书架顺序")
    p.add_argument("slug")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--top", action="store_true", help="移到第一")
    group.add_argument("--bottom", action="store_true", help="移到最后")
    group.add_argument("--position", type=int, help="目标位置，从 1 开始")
    group.add_argument("--before", help="移到某个游戏前面")
    group.add_argument("--after", help="移到某个游戏后面")
    p.set_defaults(func=cmd_layout_move)

    # schema
    p = sub.add_parser("schema", parents=[common], help="打印 /api/schema（公开）")
    p.set_defaults(func=cmd_schema)

    return parser


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 0
    api = Api(args.base_url, args.token, timeout=args.timeout, password=args.password)
    try:
        return args.func(api, args) or 0
    except ApiError as exc:
        die(api_error_text(exc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
