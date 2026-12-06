#!/usr/bin/env python3
"""站点端到端验收 - 纯标准库，无第三方依赖。

检查项：页面齐全、内部链接可达、素材存在且亮暗配对、渲染结构、
backlinks、RSS 合法（含 RFC 822 pubDate）、构建报告无断链。
"""
from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote, urlparse

HREF = re.compile(r'href="([^"]+)"')
SRC = re.compile(r'src="([^"]+)"')


def check(ok: bool, label: str, results: list[bool]) -> None:
    results.append(bool(ok))
    print(("  PASS  " if ok else "  FAIL  ") + label)


def local_target(base: Path, ref: str) -> Path | None:
    parsed = urlparse(ref)
    if parsed.scheme or parsed.netloc or parsed.fragment == "broken-link":
        return None
    raw = unquote(parsed.path)
    if not raw:
        return None
    target = (base / raw).resolve()
    if target.is_dir():
        target = target / "index.html"
    return target


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="dshpaper site verify", description=__doc__)
    ap.add_argument("--site-root", default="site")
    args = ap.parse_args(argv)

    site = Path(args.site_root)
    public = site / "public"
    results: list[bool] = []

    print("=== 站点端到端验收 ===")
    check(public.is_dir(), "public 目录存在", results)

    pages = sorted(public.rglob("index.html"))
    check(len(pages) >= 5, f"HTML 页面数量 {len(pages)} >= 5", results)

    required = [
        "index.html",
        "manifesto/index.html",
        "apps/index.html",
        "papers/nexus-native-mesh-diffusion/index.html",
        "tags/index.html",
        "graph/index.html",
    ]
    for rel in required:
        check((public / rel).is_file(), f"页面存在：{rel}", results)

    # 内部链接可达性
    broken: list[str] = []
    for page in pages:
        text = page.read_text(encoding="utf-8")
        for ref in HREF.findall(text):
            target = local_target(page.parent, ref)
            if target is not None and not target.exists():
                broken.append(f"{page.relative_to(public)} -> {ref}")
        for ref in SRC.findall(text):
            target = local_target(page.parent, ref)
            if target is not None and not target.exists():
                broken.append(f"{page.relative_to(public)} -> {ref}")
    check(not broken, f"内部链接与资源全部可达（断链 {len(broken)}）", results)
    for b in broken[:10]:
        print("        " + b)

    # 素材与亮暗配对
    assets = site / "assets"
    light = sorted(f for f in assets.glob("*.svg") if not f.stem.endswith(".dark"))
    dark = sorted(assets.glob("*.dark.svg"))
    check(len(light) > 0 and len(light) == len(dark), f"亮暗 SVG 配对 {len(light)}/{len(dark)}", results)
    for f in light + dark:
        try:
            ET.parse(f)
            ok = True
        except ET.ParseError:
            ok = False
        check(ok, f"SVG XML 合法：{f.name}", results)

    # 渲染结构
    article = (public / "papers/nexus-native-mesh-diffusion/index.html").read_text(encoding="utf-8")
    for token, label in [
        ("<table>", "Markdown 表格已渲染"),
        ("<pre><code", "代码块已渲染"),
        ("<strong>", "粗体已渲染"),
        ('class="wikilink"', "双链已渲染"),
        ('class="backlinks"', "backlinks 已生成"),
        ('class="fig-light"', "亮版图片已嵌入"),
        ('class="fig-dark"', "暗版图片已嵌入"),

        ('name="paper-uid" content="2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54"', "paper_uid 已贯穿站点"),
    ]:
        check(token in article, label, results)

    # 站点必须自包含：只允许本地 _static/ 与 assets/，任何 CDN 都算缺陷
    for label, doc in (("论文页", article), ("首页", (public / "index.html").read_text(encoding="utf-8"))):
        cdn = [t for t in ("cdn.jsdelivr", "unpkg.com", "cdnjs.", "fonts.googleapis") if t in doc]
        check(not cdn, f"{label}无外部 CDN 依赖" + (f"（发现 {cdn}）" if cdn else ""), results)

    check("没有官方开源代码" in article or "代码边界" in article, "无官方代码边界已声明", results)
    check("0.99985" in article and "0.85948" in article, "论文消融数字进入页面", results)

    home = (public / "index.html").read_text(encoding="utf-8")
    check('class="recent"' in home and "nexus-native-mesh-diffusion" in home, "首页含最新文章列表", results)
    tags = (public / "tags/index.html").read_text(encoding="utf-8")
    check("SIGGRAPH 2026" in tags, "标签索引含论文标签", results)
    graph = (public / "graph/index.html").read_text(encoding="utf-8")
    check("<circle" in graph and "<line" in graph, "图谱含节点与连线", results)

    # RSS
    feed_path = public / "feed.xml"
    check(feed_path.is_file(), "feed.xml 存在", results)
    if feed_path.is_file():
        try:
            root = ET.parse(feed_path).getroot()
            items = root.findall("./channel/item")
            check(root.tag == "rss" and len(items) >= 1, f"RSS 可解析，item {len(items)} 条", results)
            pub = items[0].findtext("pubDate", default="")
            check(bool(re.search(r"\d{2} \w{3} \d{4}", pub)), f"pubDate 为 RFC 822：{pub}", results)
        except ET.ParseError as exc:
            check(False, f"RSS XML 解析失败：{exc}", results)

    # 构建报告
    report = json.loads((public / "_build.json").read_text(encoding="utf-8"))
    check(report.get("broken_links") == [], "构建报告断链列表为空", results)

    passed = sum(results)
    total = len(results)
    print(f"\n共计 {passed}/{total} 项通过")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
