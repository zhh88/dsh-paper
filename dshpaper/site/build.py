#!/usr/bin/env python3
"""零依赖静态站点生成器 - 纯 Python 标准库。

输入：site/content/**/*.md + site/assets/*
输出：site/public/（可直接部署到 GitHub Pages / Cloudflare Pages）

功能：
- frontmatter 子集解析（key: value / key: [a, b] / 引号剥离）
- Markdown -> HTML（标题/段落/列表/表格/引用/代码/分隔线）
- [[wikilink]] 双链 + backlinks
- 亮/暗双版 SVG 自动切换
- 标签索引页、双链图谱页、RSS
- 不引任何外部 CDN：全站只依赖 _static/ 与 assets/，断网也能完整打开

设计约束：不引入任何第三方依赖；内容层格式兼容 Quartz 4 / AstroPaper 迁移。
"""
from __future__ import annotations

import argparse
import html
import json
import posixpath
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

# ---------------------------------------------------------------------------
# frontmatter
# ---------------------------------------------------------------------------


def parse_frontmatter(text: str) -> tuple[dict[str, str | list[str]], str]:
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end < 0:
        return {}, text
    raw = text[4:end]
    rest = text[end + 4 :].lstrip("\n")
    meta: dict[str, str | list[str]] = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if value.startswith("[") and value.endswith("]"):
            items = [
                v.strip().strip('"').strip("'")
                for v in value[1:-1].split(",")
                if v.strip()
            ]
            meta[key] = items
        else:
            meta[key] = value.strip('"').strip("'")
    return meta, rest


def as_list(value: str | list[str] | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


# ---------------------------------------------------------------------------
# page model
# ---------------------------------------------------------------------------


@dataclass
class Page:
    slug: str
    title: str
    meta: dict[str, str | list[str]]
    body: str
    source: Path
    out_path: str
    depth: int
    links: set[str] = field(default_factory=set)
    backlinks: set[str] = field(default_factory=set)

    @property
    def is_paper(self) -> bool:
        return self.slug.startswith("papers/")

    @property
    def date(self) -> str:
        return str(self.meta.get("date", ""))


def discover(content_dir: Path) -> list[Page]:
    pages: list[Page] = []
    for src in sorted(content_dir.rglob("*.md")):
        rel = src.relative_to(content_dir).with_suffix("").as_posix()
        slug = "index" if rel == "index" else rel
        meta, body = parse_frontmatter(src.read_text(encoding="utf-8"))
        title = str(meta.get("title") or slug)
        if slug == "index":
            out_path = "index.html"
            depth = 0
        else:
            out_path = f"{slug}/index.html"
            depth = len(slug.split("/"))
        pages.append(
            Page(
                slug=slug,
                title=title,
                meta=meta,
                body=body,
                source=src,
                out_path=out_path,
                depth=depth,
            )
        )
    return pages


# ---------------------------------------------------------------------------
# markdown renderer
# ---------------------------------------------------------------------------


def relative_url(
    from_out_path: str,
    target: str,
    by_slug: dict[str, Page],
    broken: list[str] | None = None,
    owner: str = "",
) -> str:
    """页面间相对 URL；目标不存在时记录断链。"""
    target = target.strip().lstrip("./")
    key = "index" if target in ("index", "") else target
    page = by_slug.get(key)
    if page is None:
        if broken is not None:
            broken.append(f"{owner} -> [[{target}]]")
        return "#broken-link"
    from_dir = posixpath.dirname(from_out_path) or "."
    return posixpath.relpath(page.out_path, from_dir)


def asset_path(from_out_path: str, src: str) -> str:
    if src.startswith(("http://", "https://", "data:")):
        return src
    from_dir = posixpath.dirname(from_out_path) or "."
    return posixpath.relpath(src.lstrip("/"), from_dir)


WIKI = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
CODE_SPAN = re.compile(r"`([^`]+)`")
IMG = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
LINK = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)]+)\)")
BOLD = re.compile(r"\*\*([^*]+)\*\*")
ITALIC = re.compile(r"(?<!\*)\*([^*]+)\*(?!\*)")


class Renderer:
    def __init__(self, pages: list[Page], current: Page, broken: list[str], site_root: Path):
        self.pages = pages
        self.current = current
        self.by_slug = {p.slug: p for p in pages}
        self.broken = broken
        self.site_root = site_root

    def url_to(self, target: str) -> str:
        return relative_url(
            self.current.out_path, target, self.by_slug, self.broken, self.current.slug
        )

    def asset_url(self, src: str) -> str:
        return asset_path(self.current.out_path, src)

    def inline(self, text: str) -> str:
        # 保护行内代码
        codes: list[str] = []

        def hold(m: re.Match[str]) -> str:
            codes.append(m.group(1))
            return f"\x00CODE{len(codes) - 1}\x00"

        text = CODE_SPAN.sub(hold, text)
        text = html.escape(text, quote=False)

        # 图片：亮暗双版
        def image(m: re.Match[str]) -> str:
            alt, src = m.group(1), m.group(2)
            url = self.asset_url(src)
            p = Path(src)
            dark_name = f"{p.stem}.dark{p.suffix}"
            dark_path = p.parent / dark_name
            if (self.site_root / dark_path).exists():
                dark_url = self.asset_url(f"{p.parent}/{dark_name}" if p.parent.as_posix() != "." else dark_name)
                return (
                    f'<span class="figure"><img class="fig-light" src="{html.escape(url, quote=True)}" alt="{html.escape(alt, quote=True)}" loading="lazy">'
                    f'<img class="fig-dark" src="{html.escape(dark_url, quote=True)}" alt="{html.escape(alt, quote=True)}" loading="lazy"></span>'
                )
            return f'<img src="{html.escape(url, quote=True)}" alt="{html.escape(alt, quote=True)}" loading="lazy">'

        text = IMG.sub(image, text)

        # 普通链接
        def link(m: re.Match[str]) -> str:
            label, url = m.group(1), m.group(2)
            return f'<a href="{html.escape(url, quote=True)}">{label}</a>'

        text = LINK.sub(link, text)

        # 双链
        def wiki(m: re.Match[str]) -> str:
            target, label = m.group(1), m.group(2) or m.group(1)
            self.current.links.add(target.strip())
            url = self.url_to(target)
            return f'<a class="wikilink" href="{html.escape(url, quote=True)}">{html.escape(label)}</a>'

        text = WIKI.sub(wiki, text)
        text = BOLD.sub(r"<strong>\1</strong>", text)
        text = ITALIC.sub(r"<em>\1</em>", text)

        for i, code in enumerate(codes):
            text = text.replace(
                f"\x00CODE{i}\x00",
                f'<code>{html.escape(code, quote=False)}</code>',
            )
        return text

    def render(self, text: str) -> str:
        out: list[str] = []
        lines = text.splitlines()
        i = 0
        in_code = False
        code_buf: list[str] = []
        code_lang = ""
        list_type: str | None = None
        quote_buf: list[str] = []
        table_rows: list[list[str]] = []

        def flush_list() -> None:
            nonlocal list_type
            if list_type:
                out.append(f"</{list_type}>")
                list_type = None

        def flush_quote() -> None:
            if quote_buf:
                out.append("<blockquote>" + self.inline(" ".join(quote_buf)) + "</blockquote>")
                quote_buf.clear()

        def flush_table() -> None:
            if not table_rows:
                return
            head = table_rows[0]
            body_rows = table_rows[2:] if len(table_rows) > 1 and all(
                re.fullmatch(r":?-{2,}:?", c.strip()) for c in table_rows[1]
            ) else table_rows[1:]
            out.append("<table><thead><tr>" + "".join(f"<th>{self.inline(c)}</th>" for c in head) + "</tr></thead><tbody>")
            for row in body_rows:
                out.append("<tr>" + "".join(f"<td>{self.inline(c)}</td>" for c in row) + "</tr>")
            out.append("</tbody></table>")
            table_rows.clear()

        while i < len(lines):
            line = lines[i]

            if line.startswith("```"):
                if in_code:
                    cls = f' class="language-{code_lang}"' if code_lang else ""
                    out.append(f"<pre><code{cls}>{html.escape(chr(10).join(code_buf))}</code></pre>")
                    code_buf = []
                    in_code = False
                else:
                    flush_list()
                    flush_quote()
                    flush_table()
                    in_code = True
                    code_lang = line[3:].strip()
                i += 1
                continue
            if in_code:
                code_buf.append(line)
                i += 1
                continue

            if not line.strip():
                flush_list()
                flush_quote()
                flush_table()
                i += 1
                continue

            if line.startswith("|") and line.rstrip().endswith("|"):
                flush_list()
                flush_quote()
                table_rows.append([c.strip() for c in line.strip().strip("|").split("|")])
                i += 1
                continue
            flush_table()

            if line.startswith("> "):
                flush_list()
                quote_buf.append(line[2:].strip())
                i += 1
                continue
            flush_quote()

            m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", line)
            if m:
                indent, marker, content = m.groups()
                want = "ol" if marker.endswith(".") else "ul"
                if list_type != want:
                    flush_list()
                    out.append(f"<{want}>")
                    list_type = want
                out.append(f"<li>{self.inline(content)}</li>")
                i += 1
                continue
            flush_list()

            m = re.match(r"^(#{1,6})\s+(.*)$", line)
            if m:
                level = len(m.group(1))
                out.append(f"<h{level}>{self.inline(m.group(2))}</h{level}>")
                i += 1
                continue

            if re.fullmatch(r"-{3,}", line.strip()):
                out.append("<hr>")
                i += 1
                continue

            para = [line.strip()]
            i += 1
            while i < len(lines) and lines[i].strip() and not re.match(
                r"^(#{1,6}\s|```|> |\|\s|\s*([-*]|\d+\.)\s)", lines[i]
            ):
                para.append(lines[i].strip())
                i += 1
            out.append("<p>" + self.inline(" ".join(para)) + "</p>")

        flush_list()
        flush_quote()
        flush_table()
        return "\n".join(out)


# ---------------------------------------------------------------------------
# templates
# ---------------------------------------------------------------------------

STYLE = """\
:root{--bg:#FAFAF8;--surface:#FFFFFF;--text:#242423;--muted:#66665F;--border:#E5E4DF;--accent:#1D6B55;--accent-soft:#E8F3EF;--warn:#8A2E2E;--code-bg:#F3F2EE}
html[data-theme="dark"]{--bg:#16191B;--surface:#202529;--text:#E8E8E4;--muted:#A0A29E;--border:#343A3F;--accent:#79CFB2;--accent-soft:#1C3730;--warn:#F2ADAD;--code-bg:#121618}
@media(prefers-color-scheme:dark){html:not([data-theme="light"]){--bg:#16191B;--surface:#202529;--text:#E8E8E4;--muted:#A0A29E;--border:#343A3F;--accent:#79CFB2;--accent-soft:#1C3730;--warn:#F2ADAD;--code-bg:#121618}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:16px/1.75 system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}.wikilink{border-bottom:1px dotted var(--accent)}
.wrap{max-width:820px;margin:0 auto;padding:0 24px 80px}
header.top{display:flex;justify-content:space-between;align-items:center;padding:22px 24px;border-bottom:1px solid var(--border);background:var(--surface)}
header.top .brand{font-weight:650;letter-spacing:.02em}nav{display:flex;gap:18px;align-items:center;font-size:14px}
button.theme{background:none;border:1px solid var(--border);border-radius:6px;color:var(--text);padding:5px 10px;cursor:pointer;font-size:13px}
h1{font-size:2rem;line-height:1.3;margin:40px 0 16px}h2{font-size:1.4rem;margin:40px 0 14px;padding-top:8px;border-top:1px solid var(--border)}h3{font-size:1.12rem;margin:26px 0 10px}
p{margin:14px 0}blockquote{margin:20px 0;padding:12px 18px;border-left:3px solid var(--accent);background:var(--accent-soft);color:var(--muted)}
code{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:.9em;background:var(--code-bg);padding:2px 5px;border-radius:4px}
pre{background:var(--code-bg);border:1px solid var(--border);border-radius:8px;padding:16px;overflow-x:auto;line-height:1.55}pre code{background:none;padding:0}
table{border-collapse:collapse;width:100%;margin:20px 0;font-size:.94em}th,td{border:1px solid var(--border);padding:8px 10px;text-align:left}th{background:var(--code-bg)}
hr{border:0;border-top:1px solid var(--border);margin:36px 0}
.figure{display:block;margin:24px 0}.figure img{width:100%;border:1px solid var(--border);border-radius:8px;background:#fff}.fig-dark{display:none}
html[data-theme="dark"] .fig-light{display:none}html[data-theme="dark"] .fig-dark{display:block}
@media(prefers-color-scheme:dark){html:not([data-theme="light"]) .fig-light{display:none}html:not([data-theme="light"]) .fig-dark{display:block}}
.meta-bar{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0 26px}.tag{font-size:12px;background:var(--accent-soft);color:var(--accent);border-radius:999px;padding:4px 11px}
.note{background:var(--accent-soft);border-radius:8px;padding:14px 18px;font-size:14px;color:var(--muted)}
.recent{list-style:none;padding:0}.recent li{padding:12px 0;border-bottom:1px solid var(--border)}.recent small{display:block;color:var(--muted)}
.backlinks{background:var(--code-bg);border-radius:8px;padding:14px 18px;font-size:14px;margin-top:36px}
.provenance{font-size:12px;color:var(--muted);margin:18px 0 0;padding-top:12px;border-top:1px dashed var(--border)}
.cta{margin:44px 0 8px;padding:22px 24px;border:1px solid var(--border);border-left:3px solid var(--accent);border-radius:8px;background:var(--surface)}
.cta-kicker{font-size:12px;letter-spacing:.04em;color:var(--accent);text-transform:uppercase}
.cta-title{font-size:1.18rem;font-weight:650;margin:6px 0 4px}.cta-copy{margin:0 0 14px;color:var(--muted);font-size:14px}
.cta-btn{display:inline-block;background:var(--accent);color:var(--bg);border-radius:6px;padding:9px 16px;font-size:14px;font-weight:600}
.cta-btn:hover{text-decoration:none;opacity:.9}.cta-fine{display:block;margin-top:12px;font-size:12px;color:var(--muted)}
footer{border-top:1px solid var(--border);padding:22px 24px;color:var(--muted);font-size:13px;text-align:center}
.graph-nodes text{font:11px system-ui;fill:var(--text)}.graph-nodes circle{fill:var(--accent);opacity:.85}
@media(max-width:600px){h1{font-size:1.6rem}nav{gap:10px;font-size:12px}.wrap{padding:0 16px 60px}}
"""

SCRIPT = """\
(function(){var d=document.documentElement,s=localStorage.getItem('theme');if(s)d.dataset.theme=s;
document.addEventListener('DOMContentLoaded',function(){var b=document.getElementById('theme-toggle');if(b)b.onclick=function(){
var n=d.dataset.theme==='dark'?'light':'dark';d.dataset.theme=n;localStorage.setItem('theme',n);b.textContent=n==='dark'?'☀':'◐';};
if(d.dataset.theme==='dark'){var t=document.getElementById('theme-toggle');if(t)t.textContent='☀';}
});})();
"""


def page_html(page: Page, content: str, pages: list[Page], site_title: str, base_url: str = "") -> str:
    by_slug = {p.slug: p for p in pages}

    def url(target: str) -> str:
        return relative_url(page.out_path, target, by_slug)

    def asset(src: str) -> str:
        return asset_path(page.out_path, src)

    backlinks = ""
    if page.backlinks:
        items = []
        for slug in sorted(page.backlinks):
            target = next((p for p in pages if p.slug == slug), None)
            if target:
                items.append(f'<a href="{url(slug)}">{html.escape(target.title)}</a>')
        backlinks = '<div class="backlinks"><strong>被以下页面引用</strong><br>' + " · ".join(items) + "</div>"

    tags_html = ""
    tags = as_list(page.meta.get("tags")) + as_list(page.meta.get("hardcore_tags"))
    if tags:
        tags_html = '<div class="meta-bar">' + "".join(f'<span class="tag">{html.escape(t)}</span>' for t in tags) + "</div>"

    note = ""
    if page.meta.get("official_code") and "无" in str(page.meta["official_code"]):
        note = f'<div class="note">代码边界：{html.escape(str(page.meta["official_code"]))}</div>'

    paper_uid = str(page.meta.get("paper_uid", ""))
    paper_uid_meta = (
        f'<meta name="paper-uid" content="{html.escape(paper_uid)}">\n'
        if paper_uid
        else ""
    )

    title_tag = page.title if page.title == site_title else f"{page.title} · {site_title}"
    description = str(page.meta.get("description", ""))

    # SEO: one canonical URL per page. Without it a search engine treats the
    # same article at / and /index.html as two pages and splits the ranking.
    seo_meta = ""
    if base_url:
        rel = page.out_path[: -len("index.html")] if page.out_path.endswith("index.html") else page.out_path
        canonical = base_url.rstrip("/") + "/" + rel.lstrip("/")
        seo_meta = (
            f'<link rel="canonical" href="{html.escape(canonical)}">\n'
            '<meta property="og:type" content="article">\n'
            f'<meta property="og:title" content="{html.escape(title_tag)}">\n'
            f'<meta property="og:description" content="{html.escape(description)}">\n'
            f'<meta property="og:url" content="{html.escape(canonical)}">\n'
            '<meta name="twitter:card" content="summary">\n'
        )

    # Conversion is opt-in per page: a free/unverified paper must not carry a
    # buy button. `cta_url` has to be an absolute http(s) link to be rendered.
    cta_html = ""
    cta_url = str(page.meta.get("cta_url", "")).strip()
    if cta_url.startswith(("https://", "http://")):
        cta_html = f"""<aside class="cta">
<div class="cta-kicker">把这篇拆解变成能跑的代码</div>
<div class="cta-title">{html.escape(str(page.meta.get('cta_title') or 'SIGGRAPH 2026 复现工具包'))}</div>
<p class="cta-copy">{html.escape(str(page.meta.get('cta_copy') or '深度拆解、零依赖复现脚本，以及正文里每个数字的出处。'))}</p>
<a class="cta-btn" href="{html.escape(cta_url)}">{html.escape(str(page.meta.get('cta_label') or '查看商品页 →'))}</a>
<small class="cta-fine">先用上面的免费正文判断有没有用。付费买的是整理、复现与证据链，不是论文本身。</small>
</aside>"""

    provenance_html = ""
    if paper_uid:
        repo = str(page.meta.get("evidence_repo") or "https://github.com/zhh88/dsh-paper")
        provenance_html = (
            '<div class="provenance">paper_uid <code>' + html.escape(paper_uid)
            + '</code> · 证据哈希与门禁报告可在 <a href="' + html.escape(repo)
            + '">dsh-paper</a> 核对</div>'
        )

    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title_tag)}</title>
<meta name="description" content="{html.escape(description)}">
{paper_uid_meta}{seo_meta}<link rel="stylesheet" href="{asset('_static/style.css')}">
<script src="{asset('_static/site.js')}"></script></head>
<body>
<header class="top"><div class="brand">{html.escape(site_title)}</div><nav>
<a href="{url('index')}">首页</a><a href="{url('papers/nexus-native-mesh-diffusion')}">论文拆解</a>
<a href="{url('manifesto')}">探索清单</a><a href="{url('apps')}">实验室</a>
<a href="{url('tags/index')}">标签</a><a href="{url('graph/index')}">图谱</a>
<button class="theme" id="theme-toggle" title="切换亮暗主题">◐</button></nav></header>
<main class="wrap">{note}{content}{cta_html}{provenance_html}{tags_html}{backlinks}</main>
<footer>本地 Markdown 主权 · 零依赖静态生成 · 内容代号与发布主体分层</footer>
</body></html>"""


def graph_page(pages: list[Page], out_dir: Path) -> str:
    nodes = [p for p in pages if p.slug != "index"]
    n = max(len(nodes), 1)
    import math

    coords = {}
    for i, p in enumerate(nodes):
        a = 2 * math.pi * i / n - math.pi / 2
        coords[p.slug] = (340 + 250 * math.cos(a), 250 + 190 * math.sin(a))
    edges = []
    for p in nodes:
        for target in p.links:
            if target in coords and target != p.slug:
                edges.append((p.slug, target))
    lines = ['<svg viewBox="0 0 680 500" width="100%" role="img"><title>知识库双链图谱</title>']
    for a, b in sorted(set(edges)):
        x1, y1 = coords[a]
        x2, y2 = coords[b]
        lines.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="var(--border)" stroke-width="1.5"/>')
    lines.append('<g class="graph-nodes">')
    for slug, (x, y) in coords.items():
        p = next(q for q in nodes if q.slug == slug)
        label = p.title[:9]
        lines.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="16"/>')
        lines.append(f'<text x="{x:.1f}" y="{y-24:.1f}" text-anchor="middle">{html.escape(label)}</text>')
    lines.append("</g></svg>")
    body = "<h1>双链图谱</h1><p>节点为页面，连线为 <code>[[双链]]</code>。目前规模小，先保证链接真实可达。</p>" + "\n".join(lines)
    return body


def tags_page(pages: list[Page]) -> str:
    groups: dict[str, list[Page]] = {}
    for p in pages:
        for t in as_list(p.meta.get("tags")) + as_list(p.meta.get("hardcore_tags")):
            groups.setdefault(t, []).append(p)
    if not groups:
        return "<h1>标签</h1><p>暂无标签。</p>"
    out = ["<h1>标签索引</h1>"]
    for tag in sorted(groups):
        out.append(f"<h2>{html.escape(tag)}</h2><ul>")
        for p in groups[tag]:
            rel = posixpath.relpath(p.out_path, "tags")
            out.append(f'<li><a href="{rel}">{html.escape(p.title)}</a></li>')
        out.append("</ul>")
    return "\n".join(out)


def rss_xml(pages: list[Page], site_title: str, base_url: str) -> str:
    papers = sorted([p for p in pages if p.is_paper], key=lambda p: p.date, reverse=True)
    items = []
    for p in papers:
        url = base_url.rstrip("/") + "/" + p.slug + "/"
        desc = xml_escape(str(p.meta.get("description", "")))
        try:
            pub = format_datetime(
                datetime.strptime(p.date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            )
        except ValueError:
            pub = p.date
        items.append(
            f"<item><title>{xml_escape(p.title)}</title><link>{xml_escape(url)}</link>"
            f"<guid>{xml_escape(url)}</guid><pubDate>{xml_escape(pub)}</pubDate>"
            f"<description>{desc}</description></item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<rss version="2.0"><channel><title>{xml_escape(site_title)}</title>'
        f"<link>{xml_escape(base_url)}</link><description>顶刊拆解与零依赖复现</description>"
        + "".join(items)
        + "</channel></rss>\n"
    )


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="dshpaper site build", description=__doc__)
    ap.add_argument("--site-root", default="site", help="site 目录")
    ap.add_argument("--base-url", default="https://example.github.io/repo", help="RSS 用的站点根 URL")
    ap.add_argument("--title", default="硬核技术实验室", help="站点标题")
    args = ap.parse_args(argv)

    site = Path(args.site_root)
    content = site / "content"
    public = site / "public"
    pages = discover(content)
    broken: list[str] = []

    if public.exists():
        shutil.rmtree(public)
    public.mkdir(parents=True)

    # 先渲染正文，收集双链
    rendered: dict[str, str] = {}
    for p in pages:
        r = Renderer(pages, p, broken, site)
        rendered[p.slug] = r.render(p.body)

    # 回填 backlinks：重新解析原始正文中的 wikilink（避免渲染后的 HTML 干扰）
    for p in pages:
        for m in WIKI.finditer(p.body):
            target = m.group(1).strip()
            if target in {q.slug for q in pages} and target != p.slug:
                next(q for q in pages if q.slug == target).backlinks.add(p.slug)

    # 首页注入最新文章列表
    papers = sorted([p for p in pages if p.is_paper], key=lambda p: p.date, reverse=True)
    if papers and "index" in rendered:
        recent = '\n<h2>最新拆解</h2><ul class="recent">'
        for p in papers:
            recent += (
                f'<li><a href="papers/{p.slug.split("/")[-1]}/">{html.escape(p.title)}</a>'
                f"<small>{html.escape(str(p.meta.get('venue', '')))} · {html.escape(p.date)}</small></li>"
            )
        rendered["index"] += recent + "</ul>"

    # 生成虚拟页面：标签、图谱
    tag_page = Page("tags/index", "标签索引", {}, tags_page(pages), content / "tags.md", "tags/index.html", 2)
    graph_p = Page("graph/index", "双链图谱", {}, graph_page(pages, public), content / "graph.md", "graph/index.html", 2)
    pages.extend([tag_page, graph_p])
    rendered[tag_page.slug] = tag_page.body
    rendered[graph_p.slug] = graph_p.body

    # 写 HTML
    for p in pages:
        target = public / p.out_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page_html(p, rendered[p.slug], pages, args.title, args.base_url), encoding="utf-8")

    # 静态资源
    static_dir = public / "_static"
    static_dir.mkdir(exist_ok=True)
    (static_dir / "style.css").write_text(STYLE, encoding="utf-8")
    (static_dir / "site.js").write_text(SCRIPT, encoding="utf-8")
    if (site / "assets").exists():
        shutil.copytree(site / "assets", public / "assets", dirs_exist_ok=True)

    # GitHub Pages：关掉 Jekyll，否则 `_static/` 这类下划线目录会被吞掉
    (public / ".nojekyll").write_text("", encoding="utf-8")

    (public / "feed.xml").write_text(rss_xml(pages, args.title, args.base_url), encoding="utf-8")
    (public / "_build.json").write_text(
        json.dumps(
            {
                "built_at": datetime.now(timezone.utc).isoformat(),
                "pages": [p.slug for p in pages],
                "broken_links": sorted(set(broken)),
                "base_url": args.base_url,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(f"站点已生成：{public}")
    print(f"页面 {len(pages)} 个，素材 {len(list((public / 'assets').glob('*')))} 个" if (public / 'assets').exists() else f"页面 {len(pages)} 个")
    if broken:
        print(f"警告：{len(set(broken))} 个断链 -> {sorted(set(broken))}")
    else:
        print("断链检查：0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
