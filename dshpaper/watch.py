#!/usr/bin/env python3
"""网页变更监测：盯住没有 RSS 的一手页面（Ke-Sen changelog 等）。

零依赖，标准库实现。原理：保存上次抓取的 ETag / Last-Modified / 正文哈希与正文，
只有发生变化时才输出摘要，并用 difflib 给出新增行。适合低频、静态、无 feed 的页面。
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

USER_AGENT = "dsh-paper-page-watch/1.0 (personal research use)"
MAX_TEXT = 200_000


def fetch(url: str, timeout: int = 20) -> dict | None:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_TEXT)
            return {
                "etag": response.headers.get("ETag", ""),
                "last_modified": response.headers.get("Last-Modified", ""),
                "text": raw.decode("utf-8", errors="replace"),
            }
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "code", None) or str(exc)
        print(f"[warn] 抓取失败 {url} -> {reason}", file=sys.stderr)
        return None


def fingerprint(record: dict) -> str:
    payload = f"{record.get('etag', '')}|{record.get('last_modified', '')}|{record.get('text', '')}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def diff_lines(old_text: str, new_text: str, limit: int = 40) -> list[str]:
    old = old_text.splitlines()
    new = new_text.splitlines()
    lines = list(
        difflib.unified_diff(old, new, fromfile="previous", tofile="current", n=1, lineterm="")
    )[:limit]
    additions = [line for line in lines if line.startswith("+") and not line.startswith("+++")]
    return additions or lines[:limit]


def load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return default


def build_digest(results: list[dict], date_str: str) -> str:
    lines = [
        f"# 网页变更监测 · {date_str}",
        "",
        f"> 本次监测 {len(results)} 个页面；有变更 {sum(1 for r in results if r['status'] == 'changed')} 个。",
        "",
    ]
    for result in results:
        status = result["status"]
        label = {"new": "首次收录", "changed": "内容变更", "same": "无变化", "error": "抓取失败"}[status]
        lines += [f"## {result['name']} — {label}", "", f"- URL：{result['url']}"]
        if result.get("detail"):
            lines.append(f"- 详情：{result['detail']}")
        for line in result.get("additions", [])[:12]:
            lines.append(f"  - `{line[:200]}`")
        lines.append("")
    lines += [
        "---",
        "",
        "首次收录不等于新论文，只表示页面开始被监测；「内容变更」才需要打开页面核对新增条目。",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dshpaper watch", description="无 RSS 的一手页面变更监测（零依赖）"
    )
    parser.add_argument("--config", default="", help="页面配置 JSON，默认 config/watch_pages.json")
    parser.add_argument("--state", default="", help="状态文件，默认 inbox/.pages.json")
    parser.add_argument("--output", default="", help="输出 Markdown，默认 inbox/pages-<日期>.md")
    parser.add_argument("--fixture", default="", help="离线夹具 JSON：{url: 本地文件路径}")
    parser.add_argument("--delay", type=float, default=1.0, help="请求间隔秒数")
    args = parser.parse_args(argv)

    root = Path(__file__).resolve().parents[1]
    config_path = Path(args.config) if args.config else root / "config" / "watch_pages.json"
    state_path = Path(args.state) if args.state else root / "inbox" / ".pages.json"
    output_path = (
        Path(args.output)
        if args.output
        else root / "inbox" / f"pages-{datetime.now().strftime('%Y-%m-%d')}.md"
    )

    config = load_json(config_path, {"pages": []})
    fixture = load_json(Path(args.fixture), {}) if args.fixture else {}
    pages = config.get("pages", [])
    state = load_json(state_path, {})
    results = []

    for index, page in enumerate(pages):
        if index and not fixture:
            time.sleep(args.delay)
        url = page.get("url", "")
        name = page.get("name") or url
        if fixture:
            local = fixture.get(url)
            if not local or not Path(local).exists():
                results.append({"name": name, "url": url, "status": "error", "detail": "夹具文件不存在"})
                continue
            record = {
                "etag": "",
                "last_modified": "",
                "text": Path(local).read_text(encoding="utf-8", errors="replace")[:MAX_TEXT],
            }
        else:
            record = fetch(url)
            if record is None:
                results.append({"name": name, "url": url, "status": "error", "detail": "请求失败"})
                continue

        new_fp = fingerprint(record)
        previous = state.get(url)
        if previous is None:
            status, detail, additions = "new", "首次抓取，已保存基线", []
        elif previous.get("fingerprint") == new_fp:
            status, detail, additions = "same", "", []
        else:
            status = "changed"
            detail = f"哈希 {previous.get('fingerprint', '')[:12]} → {new_fp[:12]}"
            additions = diff_lines(previous.get("text", ""), record["text"])
        state[url] = {
            "fingerprint": new_fp,
            "text": record["text"],
            "etag": record.get("etag", ""),
            "last_modified": record.get("last_modified", ""),
            "checked_at": datetime.now().isoformat(timespec="seconds"),
        }
        results.append({"name": name, "url": url, "status": status, "detail": detail, "additions": additions})

    digest = build_digest(results, datetime.now().strftime("%Y-%m-%d"))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(digest, encoding="utf-8")
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")

    counts = {status: sum(1 for r in results if r["status"] == status) for status in ("new", "changed", "same", "error")}
    print(f"首次 {counts['new']} / 变更 {counts['changed']} / 无变化 {counts['same']} / 失败 {counts['error']}")
    print(f"简报已写入：{output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
