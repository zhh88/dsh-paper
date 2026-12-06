#!/usr/bin/env python3
"""论文雷达：把 arXiv 分类 RSS（可选 HF Daily Papers）收敛成一份选题收件箱。

零依赖，仅用 Python 标准库。设计约束：
- arXiv 官方要求每 3 秒最多 1 次请求、单连接，脚本严格串行并留 3.2 秒间隔。
- 去重按 arXiv 基础 ID（去掉 v1/v2 版本后缀），跨分类同篇只留一条。
- state 文件记住已见 ID，重复运行不会重复推送同一篇。
- 单一数据源失败不影响其他源，失败原因写进简报，不静默吞掉。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ARXIV_RSS = "https://rss.arxiv.org/rss/{cat}"
ARXIV_API = "https://export.arxiv.org/api/query"
HF_DAILY = "https://huggingface.co/api/daily_papers?date={date}"
USER_AGENT = "dsh-paper-radar/1.0 (personal research use)"
ID_RE = re.compile(r"(\d{4}\.\d{4,5})(?:v\d+)?")
ANNOUNCE_RE = re.compile(r"Announce Type:\s*([A-Za-z-]+)", re.I)
DEFAULT_KEYWORDS = "gaussian,splatting,SLAM,embodied,physics,NeRF,RTK"


def base_id(raw: str) -> str | None:
    """从 guid/link/arxiv id 中抽出不带版本号的基础 ID。"""
    match = ID_RE.search(raw or "")
    return match.group(1) if match else None


def fetch_text(url: str, timeout: int = 20) -> str | None:
    """单次 GET；429/503 按 arXiv 规则不重试，直接返回 None。"""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8", errors="replace")
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "code", None) or str(exc)
        print(f"[warn] 拉取失败 {url} -> {reason}", file=sys.stderr)
        return None


def _clean_description(text: str) -> tuple[str, str]:
    announce_match = ANNOUNCE_RE.search(text)
    announce = announce_match.group(1).lower() if announce_match else "unknown"
    cleaned = ANNOUNCE_RE.sub("", text)
    cleaned = cleaned.replace("Abstract:", " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return announce, cleaned


def parse_arxiv_rss(xml_text: str, category: str) -> list[dict]:
    """解析 arXiv RSS 2.0；坏 XML 直接抛出，由调用方决定降级。"""
    root = ET.fromstring(xml_text)
    items = []
    for node in root.findall(".//item"):
        def field(name: str) -> str:
            return (node.findtext(name) or "").strip()

        guid = field("guid")
        link = field("link")
        raw_id = base_id(guid) or base_id(link)
        if not raw_id:
            continue
        announce, abstract = _clean_description(field("description"))
        items.append(
            {
                "id": raw_id,
                "title": re.sub(r"\s+", " ", field("title")),
                "url": link or f"https://arxiv.org/abs/{raw_id}",
                "published": field("pubDate"),
                "abstract": abstract,
                "announce": announce,
                "source": f"arxiv:{category}",
                "score": None,
            }
        )
    return items


def rss_skip_note(xml_text: str, category: str) -> str | None:
    """arXiv RSS 用 skipDays 声明周末/假日停更；空 feed 不等于抓取失败。"""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None
    skip = {node.text.strip() for node in root.findall(".//skipDays/day") if node.text}
    today = datetime.now().strftime("%A")
    if today in skip:
        return f"arXiv {category}: {today} 为官方 skipDays，RSS 按规则停更"
    return None


def parse_arxiv_atom(xml_text: str) -> list[dict]:
    """解析 arXiv 检索 API 的 Atom 1.0 响应（用于多日回溯）。"""
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(xml_text)
    items = []
    for node in root.findall("a:entry", ns):
        raw_id = base_id(node.findtext("a:id", "", ns))
        if not raw_id:
            continue
        items.append(
            {
                "id": raw_id,
                "title": re.sub(r"\s+", " ", node.findtext("a:title", "", ns)),
                "url": f"https://arxiv.org/abs/{raw_id}",
                "published": node.findtext("a:published", "", ns),
                "abstract": re.sub(r"\s+", " ", node.findtext("a:summary", "", ns)),
                "announce": "api-submitted",
                "source": "arxiv-api",
                "score": None,
            }
        )
    return items


def _within_days(item: dict, days: int | None) -> bool:
    if not days:
        return True
    raw = item.get("published") or ""
    try:
        published = parsedate_to_datetime(raw)
    except (TypeError, ValueError, IndexError):
        return True  # 日期不可解析时保留，交人工判断，避免误杀
    if published.tzinfo is None:
        published = published.replace(tzinfo=timezone.utc)
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    return published >= cutoff


def fetch_arxiv(categories: list[str], days: int | None, delay: float = 3.2) -> tuple[list[dict], list[str], list[str]]:
    """串行拉取分类 RSS，严格遵守 arXiv 的 3 秒间隔。"""
    items: list[dict] = []
    failures: list[str] = []
    notes: list[str] = []
    for index, category in enumerate(categories):
        if index:
            time.sleep(delay)
        url = ARXIV_RSS.format(cat=category)
        text = fetch_text(url)
        if text is None:
            failures.append(f"arXiv {category}: 请求失败")
            continue
        try:
            parsed = parse_arxiv_rss(text, category)
        except ET.ParseError as exc:
            failures.append(f"arXiv {category}: XML 解析失败 ({exc})")
            continue
        note = rss_skip_note(text, category)
        if note:
            notes.append(note)
        items.extend(item for item in parsed if _within_days(item, days))
    return items, failures, notes


def fetch_arxiv_api(categories: list[str], days: int, delay: float = 3.2) -> tuple[list[dict], list[str]]:
    """由 arXiv 检索 API 按 submittedDate 回溯多日（RSS 只有当日一批）。"""
    items: list[dict] = []
    failures: list[str] = []
    now = datetime.now(timezone.utc)
    start = (now - timedelta(days=days)).strftime("%Y%m%d%H%M")
    end = (now + timedelta(days=1)).strftime("%Y%m%d%H%M")
    for index, category in enumerate(categories):
        if index:
            time.sleep(delay)
        query = f"cat:{category} AND submittedDate:[{start} TO {end}]"
        url = ARXIV_API + "?" + urllib.parse.urlencode(
            {
                "search_query": query,
                "sortBy": "submittedDate",
                "sortOrder": "descending",
                "max_results": 100,
            }
        )
        text = fetch_text(url)
        if text is None:
            failures.append(f"arXiv API {category}: 请求失败")
            continue
        try:
            items.extend(parse_arxiv_atom(text))
        except ET.ParseError as exc:
            failures.append(f"arXiv API {category}: XML 解析失败 ({exc})")
    return items, failures


def fetch_hf(date_str: str, min_upvotes: int) -> tuple[list[dict], list[str]]:
    """HF Daily Papers 为可选源；当前网络不可达时只记录失败，不影响 arXiv。"""
    text = fetch_text(HF_DAILY.format(date=date_str))
    if text is None:
        return [], [f"HF Daily Papers {date_str}: 请求失败"]
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        return [], [f"HF Daily Papers {date_str}: JSON 解析失败 ({exc})"]
    items = []
    for row in payload if isinstance(payload, list) else []:
        paper = row.get("paper") or {}
        raw_id = base_id(str(paper.get("id") or ""))
        if not raw_id:
            continue
        upvotes = int(row.get("upvotes") or paper.get("upvotes") or 0)
        if upvotes < min_upvotes:
            continue
        items.append(
            {
                "id": raw_id,
                "title": re.sub(r"\s+", " ", str(paper.get("title") or "")),
                "url": f"https://arxiv.org/abs/{raw_id}",
                "published": str(paper.get("publishedAt") or date_str),
                "abstract": re.sub(r"\s+", " ", str(paper.get("summary") or "")),
                "announce": "community",
                "source": "hf-daily",
                "score": upvotes,
            }
        )
    return items, []


def match_keywords(items: list[dict], keywords: list[str], mode: str) -> list[dict]:
    if not keywords:
        return list(items)
    patterns = [
        (keyword, re.compile(r"(?<!\w)" + re.escape(keyword) + r"(?!\w)", re.I))
        for keyword in keywords
    ]
    result = []
    for item in items:
        haystack = f"{item.get('title', '')} {item.get('abstract', '')}"
        hits = [word for word, pattern in patterns if pattern.search(haystack)]
        hit = len(hits) == len(patterns) if mode == "all" else bool(hits)
        if hit:
            copied = dict(item)
            copied["hits"] = hits
            result.append(copied)
    return result


def dedupe(items: list[dict]) -> tuple[list[dict], int]:
    """按基础 ID 去重，保留信息更完整（有摘要或有点赞数）的一条。"""
    best: dict[str, dict] = {}
    for item in items:
        key = item["id"]
        current = best.get(key)
        if current is None:
            best[key] = item
            continue
        current_rank = (len(current.get("abstract", "")), current.get("score") or 0)
        new_rank = (len(item.get("abstract", "")), item.get("score") or 0)
        if new_rank > current_rank:
            merged = dict(item)
            merged["hits"] = list(dict.fromkeys(current.get("hits", []) + item.get("hits", [])))
            merged["source"] = f"{current['source']}+{item['source']}"
            best[key] = merged
        else:
            current["hits"] = list(dict.fromkeys(current.get("hits", []) + item.get("hits", [])))
            current["source"] = f"{current['source']}+{item['source']}"
    return list(best.values()), 0


def load_state(path: Path) -> list[str]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return list(data.get("seen", [])) if isinstance(data, dict) else []
    except (json.JSONDecodeError, OSError):
        return []


def save_state(path: Path, seen: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"seen": seen[-5000:]}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def build_digest(items: list[dict], meta: dict) -> str:
    lines = [
        f"# 论文雷达 · {meta['date']}",
        "",
        f"> 源：{', '.join(meta['sources']) or '无'}",
        f"> 关键词：{', '.join(meta['keywords']) or '未设置（全量）'}（匹配模式：{meta['mode']}）",
        f"> 去重后 {len(items)} 篇；抓取 {meta['fetched']} 条 / 关键词命中 {meta['matched']} 条 / 历史已见 {meta['skipped_seen']} 条",
        "",
    ]
    if meta.get("notes"):
        lines += ["> 源状态：" + "；".join(meta["notes"]), ""]
    if meta.get("failures"):
        lines += ["> 降级记录：" + "；".join(meta["failures"]), ""]
    if not items:
        lines += ["_本轮没有新增候选。注意 arXiv RSS 在周末与假日按官方 skipDays 停更，此时应改用 `--api-days` 回溯。_", ""]
    for index, item in enumerate(items, 1):
        score = f" · HF {item['score']} 票" if item.get("score") is not None else ""
        lines += [
            f"## {index}. {item['title'] or '(无标题)'}",
            "",
            f"- ID：`{item['id']}` · 源：`{item['source']}` · 公告：{item.get('announce', 'unknown')}{score}",
            f"- 链接：{item['url']}",
            f"- 命中：{', '.join(item.get('hits', [])) or '—'}",
            f"- 摘要摘录：{item.get('abstract', '')[:320] or '—'}",
            "",
        ]
    lines += [
        "---",
        "",
        "**进入下一步的条件**：确认是 arXiv 预印本还是官方 proceedings 版本；",
        "预印本只作抢选题，成稿前必须按 `docs/sources.md` 用官方来源复核标题、作者、DOI 与最终版本。",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dshpaper radar", description="arXiv / HF 论文情报雷达（零依赖）"
    )
    parser.add_argument("--categories", default="cs.GR,cs.RO,cs.CV", help="arXiv 分类，逗号分隔")
    parser.add_argument("--keywords", default=DEFAULT_KEYWORDS, help="关键词，逗号分隔；空串表示不过滤")
    parser.add_argument("--match", choices=("any", "all"), default="any", help="关键词匹配模式")
    parser.add_argument("--days", type=int, default=7, help="只看最近 N 天；0 表示不限")
    parser.add_argument("--api-days", type=int, default=0, help=">0 时追加 arXiv 检索 API 回溯最近 N 天（周末必需）")
    parser.add_argument("--hf", action="store_true", help="附加 HF Daily Papers（网络不可达时自动降级）")
    parser.add_argument("--hf-date", default="", help="HF 榜单日期 YYYY-MM-DD，默认今天")
    parser.add_argument("--min-upvotes", type=int, default=0, help="HF 最低点赞数")
    parser.add_argument("--fixture", default="", help="用本地 RSS XML 代替网络（离线测试用）")
    parser.add_argument("--state", default="", help="已见 ID 状态文件；默认 inbox/.seen.json")
    parser.add_argument("--no-state", action="store_true", help="不读写状态文件")
    parser.add_argument("--output", default="", help="输出 Markdown 路径；默认 inbox/<今天>.md")
    args = parser.parse_args(argv)

    root = Path(__file__).resolve().parents[1]
    inbox = root / "inbox"
    state_path = Path(args.state) if args.state else inbox / ".seen.json"
    output_path = Path(args.output) if args.output else inbox / f"{datetime.now().strftime('%Y-%m-%d')}.md"
    keywords = [word.strip() for word in args.keywords.split(",") if word.strip()]
    categories = [cat.strip() for cat in args.categories.split(",") if cat.strip()]
    failures: list[str] = []
    notes: list[str] = []
    sources: list[str] = []

    if args.fixture:
        xml_text = Path(args.fixture).read_text(encoding="utf-8")
        fetched = parse_arxiv_rss(xml_text, "fixture")
        fetched = [item for item in fetched if _within_days(item, args.days)]
        sources.append("fixture")
    else:
        fetched, arxiv_failures, notes = fetch_arxiv(categories, args.days)
        failures.extend(arxiv_failures)
        sources.extend(f"arxiv:{cat}" for cat in categories if not any(cat in f for f in arxiv_failures))
        if args.api_days > 0:
            api_items, api_failures = fetch_arxiv_api(categories, args.api_days)
            fetched.extend(api_items)
            failures.extend(api_failures)
            if not api_failures:
                sources.append("arxiv-api")
        if args.hf:
            hf_items, hf_failures = fetch_hf(args.hf_date or datetime.now().strftime("%Y-%m-%d"), args.min_upvotes)
            fetched.extend(hf_items)
            failures.extend(hf_failures)
            if not hf_failures:
                sources.append("hf-daily")

    matched = match_keywords(fetched, keywords, args.match)
    unique, _ = dedupe(matched)

    skipped_seen = 0
    seen = []
    if not args.no_state:
        seen = load_state(state_path)
        known = set(seen)
        fresh = [item for item in unique if item["id"] not in known]
        skipped_seen = len(unique) - len(fresh)
        unique = fresh
        seen.extend(item["id"] for item in unique)

    unique.sort(key=lambda item: (item.get("score") or 0, item.get("published", "")), reverse=True)
    digest = build_digest(
        unique,
        {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "sources": sources,
            "keywords": keywords,
            "mode": args.match,
            "fetched": len(fetched),
            "matched": len(matched),
            "skipped_seen": skipped_seen,
            "failures": failures,
            "notes": notes,
        },
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(digest, encoding="utf-8")
    if not args.no_state:
        save_state(state_path, seen)

    print(f"抓取 {len(fetched)} / 命中 {len(matched)} / 新增 {len(unique)} / 历史已见 {skipped_seen}")
    print(f"简报已写入：{output_path}")
    if notes:
        print("源状态：" + "；".join(notes))
    if failures:
        print("降级：" + "；".join(failures))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
