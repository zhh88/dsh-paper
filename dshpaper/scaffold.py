#!/usr/bin/env python3
"""Scaffold a new paper topic that states exactly what is still missing.

    dshpaper new --slug nerf-slam --title "神经辐射场 SLAM" --discipline rendering

The scaffold deliberately does **not** pass `dshpaper check`. It creates the
skeleton (four sections, repro script, tests, repo README, distribution kit) and
then prints the failing rubric rules as the to-do list. A scaffold that went
green on its own would be a fake gate, so the stub script exits non-zero and the
single test fails on purpose.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from . import rubric
from .contract import write_text_lf

PAPER_TMPL = """---
title: "{title}"
handle: "【待填：你的公开代号】"
venue: "【待核实：会议 / 期刊全称】"
year: "【待核实】"
paper: "【待核实：论文英文原题】"
authors: "【待核实】"
arxiv: "【待核实：arXiv ID 或 DOI】"
official_code: "【待核实：URL 或「无」】"
license_spdx: "【待核实：论文/代码许可证】"
discipline: "{discipline}"
hardcore_tags: ["科普图解", "公式推导", "附复现代码"]
date: "{today}"
slug: "{slug}"
---

> 脚手架。所有「待核实」占位必须在发布前替换为可核对事实。
> `dshpaper check --topic <本目录>` 的失败项就是待办清单。

## 1. 30 秒看懂

【待填】用三句话说清：论文解决什么问题、怎么解决、结论有多硬。

## 2. 核心原理图解

【待填】先写直觉，再写公式。图必须自绘为 `assets/fig1-*.svg`。

## 3. 关键算法与代码复现

【待填】给 `repro_minimal.py` 的每一步配文字，标明哪一步是机制复现、哪一步不是。

## 4. 工程落地与移动端应用联想

【待填】什么场景真的用得上，代价是什么。
"""

README_TMPL = """# {title} — 最小复现

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/)

> 脚手架。下面每一节都是待办。

## 一键运行

```bash
python repro_minimal.py
python -m unittest discover -s tests
```

## 评测口径

【待填】指标定义、输入条件、硬件前提。指标不是普适承诺。

## 素材

【待填】`assets/` 下的自绘图说明。
"""

DIST_TMPL = """# 分发物料 — {title}

> 脚手架。四个平台各写一版，所有外链带 `utm_source` / `utm_campaign`。

## X / GitHub

【待填】一句钩子 + 图 + 链接（带 utm_source=github）。

## 知乎

【待填】长文导语 + 结论前置。

## 小红书

【待填】三行内说完，配信息图。

## B站

【待填】视频脚本大纲（0-15s 钩子、15-90s 原理、90-180s 代码）。
"""

REPRO_TMPL = '''#!/usr/bin/env python3
"""{title} — 零依赖最小复现（脚手架）。

只允许标准库。真正的实现写在 TODO 处，实现前脚本必须失败，
否则等于给门禁放行一个空壳。
"""
import sys


def main() -> int:
    print("=== {slug} minimal reproduction ===")
    print("TODO: 实现核心算法，并用断言固定至少一个可核对的结论。")
    # 真实实现就写在这里，例如：
    #   result = core_step(inputs)
    #   assert abs(result - expected) < 1e-6
    raise SystemExit("scaffold: 最小复现未实现，门禁按设计不通过")


if __name__ == "__main__":
    sys.exit(main())
'''

TEST_TMPL = '''"""Core assertions for {slug}.

The scaffold test fails on purpose: `dshpaper check` must not go green on a
skeleton. Replace the failure with real assertions once the algorithm is in.
"""
import unittest


class TestCore(unittest.TestCase):
    def test_placeholder(self):
        self.fail("scaffold: 补上真实的数值断言后再删掉这行")


if __name__ == "__main__":
    unittest.main()
'''


def repo_relative(p: Path) -> str:
    """Prefer a repo-relative posix path; fall back to absolute when outside cwd.

    An absolute `paper_dir` in the manifest breaks on every other machine, and on
    Windows a backslash path silently defeats any `in`-based sanity check.
    """
    try:
        return p.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return p.resolve().as_posix()


def scaffold(slug: str, title: str, discipline: str, into: str, extra: dict | None = None) -> Path:
    dest = Path(into) / slug
    if dest.exists():
        raise SystemExit(f"目标已存在：{dest}")

    today = date.today().isoformat()
    (dest / "assets").mkdir(parents=True)
    (dest / "tests").mkdir(parents=True)

    write_text_lf(dest / "paper.md", PAPER_TMPL.format(title=title, slug=slug,
                                                       discipline=discipline, today=today))
    write_text_lf(dest / "repo-README.md", README_TMPL.format(title=title))
    write_text_lf(dest / "distribution-kit.md", DIST_TMPL.format(title=title))
    write_text_lf(dest / "repro_minimal.py", REPRO_TMPL.format(title=title, slug=slug))
    write_text_lf(dest / "tests" / "test_core.py", TEST_TMPL.format(slug=slug))

    manifest = {
        "schema_version": "1.0",
        "status": "scaffold",
        "slug": slug,
        "title": title,
        "discipline": discipline,
        "year": None,
        "venue": None,
        "doi": None,
        "arxiv_id": None,
        "license_spdx": "NOASSERTION",
        "score": None,
        "evidence": [],
        "metrics": [],
        "pricing": {"creem": None, "gumroad": None},
        "paper_dir": repo_relative(dest),
        "created_at": today,
        "notes": "脚手架产物：元数据与证据未核实前不得发布",
    }
    if extra:
        manifest.update(extra)
    write_text_lf(dest / "paper-manifest.json",
                  json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return dest


def run(slug: str, title: str, discipline: str, into: str, *, quiet: bool = False) -> int:
    rub = rubric.load_rubric()
    if discipline not in rub["disciplines"]:
        print(f"未知 discipline: {discipline}（可选：{', '.join(rub['disciplines'])}）", file=sys.stderr)
        return 2

    dest = scaffold(slug, title, discipline, into)
    print(f"已创建 {dest}")
    for f in sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()):
        print(f"  + {f}")

    report = rubric.evaluate(dest)
    print(f"\n当前验收：{len(report.passed)}/{len(report.results)} 通过 —— 剩下的就是待办清单：")
    for r in report.failed:
        print(f"  [ ] {r.message}")
        if r.hint:
            print(f"      → {r.hint}")

    print(
        "\n录入顺序建议：\n"
        "  1. 核实元数据（DOI / arXiv / 许可证）并写入 paper-manifest.json\n"
        "  2. 实现 repro_minimal.py，删掉 tests 里那条 false 断言\n"
        "  3. 补齐四段正文与自绘 assets/fig*.svg\n"
        "  4. 填 distribution-kit.md 四平台版本（外链带 utm）\n"
        "  5. dshpaper flywheel uid → capture → verify --register → site import\n"
        "\n全绿之前不要发布：结构门禁不通过的文章，内容可信度没有证据。"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    rub = rubric.load_rubric()
    parser = argparse.ArgumentParser(prog="dshpaper new", description="scaffold a new paper topic")
    parser.add_argument("--slug", required=True, help="目录名与 site slug，例如 nerf-slam")
    parser.add_argument("--title", required=True)
    parser.add_argument("--discipline", default="generic",
                        choices=sorted(rub["disciplines"]),
                        help="决定验收规则集：" + " / ".join(
                            f"{k}={v['label']}" for k, v in rub["disciplines"].items()))
    parser.add_argument("--into", default="examples", help="父目录，默认 examples/")
    args = parser.parse_args(argv)
    return run(args.slug, args.title, args.discipline, args.into)


if __name__ == "__main__":
    sys.exit(main())
