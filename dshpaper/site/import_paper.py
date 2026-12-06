#!/usr/bin/env python3
"""把 examples/<topic>/paper.md 导入站点内容层 - 纯标准库。

只做三类最小适配，不改正文结论：
1. frontmatter 追加站点字段（tags / description / source_repo）
2. 图片文字引用 `**图 N：…**（`assets/x.svg`）` -> Markdown 图片语法
3. 追加「相关」双链区块，便于知识图谱互联

素材从原样例目录复制到 site/assets；亮版原名，暗版由 make_dark_svg.py 生成。
"""
from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

from ..contract import write_text_lf


def add_frontmatter_fields(text: str, tags: list[str], description: str, repo: str) -> str:
    if not text.startswith("---\n"):
        return text
    end = text.find("\n---", 4)
    if end < 0:
        return text
    fm = text[4:end]
    rest = text[end + 4 :]
    extra = (
        f'tags: [{", ".join(chr(34) + t + chr(34) for t in tags)}]\n'
        f'description: "{description}"\n'
        f'source_repo: "{repo}"\n'
    )
    return "---\n" + fm.rstrip() + "\n" + extra + "---" + rest


IMAGE_REF = re.compile(r"\*\*(图\s*\d+[^*]+)\*\*（`(assets/[^`]+\.svg)`）")


def convert_images(text: str) -> tuple[str, list[str]]:
    found: list[str] = []

    def repl(m: re.Match[str]) -> str:
        found.append(m.group(2))
        return f"![{m.group(1).strip()}]({m.group(2)})"

    return IMAGE_REF.sub(repl, text), found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="dshpaper site import", description=__doc__)
    ap.add_argument("--src", required=True, help="源 paper.md 路径")
    ap.add_argument("--assets", required=True, help="源 assets 目录")
    ap.add_argument("--site-root", required=True, help="site 目录")
    ap.add_argument("--slug", required=True, help="站点 URL slug")
    ap.add_argument("--description", required=True, help="一句话摘要")
    ap.add_argument(
        "--tags",
        default="顶刊拆解,网格生成,扩散模型",
        help="逗号分隔标签",
    )
    ap.add_argument("--repo", default="", help="本地复现仓库相对路径")
    args = ap.parse_args(argv)

    src = Path(args.src)
    site = Path(args.site_root)
    text = src.read_text(encoding="utf-8")

    text, images = convert_images(text)
    tags = [t.strip() for t in args.tags.split(",") if t.strip()]
    text = add_frontmatter_fields(text, tags, args.description, args.repo)

    # 相关双链：只有目标页存在时才写，避免死链
    related = []
    for target, label in [
        ("manifesto", "我在探索什么"),
        ("apps", "独立实验室"),
    ]:
        if (site / "content" / f"{target}.md").exists():
            related.append(f"- [[{target}|{label}]]")
    if related:
        text = text.rstrip() + "\n\n## 相关\n\n" + "\n".join(related) + "\n"

    out = site / "content" / "papers" / f"{args.slug}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    write_text_lf(out, text)  # 站点内容要入库，必须锁 LF，否则跨平台哈希漂移

    # 复制亮版素材
    copied = 0
    for name in images:
        s = Path(args.assets) / Path(name).name
        if s.exists():
            shutil.copy2(s, site / "assets" / s.name)
            copied += 1

    print(f"已导入：{out}")
    print(f"图片引用 {len(images)} 处，素材复制 {copied} 个")
    print(f"标签：{', '.join(tags)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
