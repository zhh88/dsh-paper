#!/usr/bin/env python3
"""Turn published articles into one bundle that can actually be sold.

    dshpaper package --bundle products/siggraph-2026-repro-kit.json
    dshpaper package --bundle products/x.json --platform gumroad --json

Why a bundle and not per-article listings
-----------------------------------------
The break-even math says it plainly: at $19 an article needs ~9 sales to repay
its cost, and each of those sales needs its own audience. A bundle sells one
audience once and repays several articles. The unit economics improve because
acquisition is paid once, not because the content got cheaper.

What is deliberately NOT in the bundle
--------------------------------------
No paper PDF, no figure lifted from a paper, no excerpt long enough to be a
substitute for reading it. Evidence ships as `url + sha256 + license` so the
buyer can re-download and verify the numbers themselves. That is both the legal
line (the source license governs the source, not our commentary) and the honest
one: a bundle that ships the PDF is a bundle that ships someone else's work.

The gate here is real: a bundle whose articles fail the provenance audit is
refused, not packaged with a warning. Gate 0 (demand) refuses too — an article
nobody asked for is not a product, however clean its provenance is. A bundle can
name `allow_unverified_papers` to keep maintaining an already-listed product;
those names are printed as warnings in the bundle README and the listing, so
accepting that risk is a visible decision and not a silent bypass.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

from . import demand as demand_gate
from .audit import audit, economics, read_frontmatter
from .contract import write_text_lf
from .distribute import PLATFORMS, take_home

#: files that would mean we are redistributing someone else's work
FORBIDDEN_SUFFIXES = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".zip", ".bin"}


def _write(path: Path, text: str) -> None:
    """write_text_lf, but creates the parent directory first."""
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text_lf(path, text)


def load_bundle(path: Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for key in ("slug", "title", "papers"):
        if not data.get(key):
            raise ValueError(f"bundle 缺字段 {key}")
    if not isinstance(data["papers"], list) or not data["papers"]:
        raise ValueError("bundle.papers 必须是非空数组")
    return data


def check_sellable(topic: Path, *, check_demand: bool = True) -> list[str]:
    """Reasons this article cannot be sold. Empty list means it can."""
    problems: list[str] = []
    manifest_path = topic / "paper-manifest.json"
    if not manifest_path.is_file():
        return [f"{topic.name}: 没有 paper-manifest.json，从未进入证据链"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    row = audit(topic)
    if not row["ok"]:
        problems.extend(f"{topic.name}: {f}" for f in row["findings"])
    ratio = row["numbers"]["trace_ratio"]
    if ratio is not None and ratio < 1.0:
        problems.append(
            f"{topic.name}: 指标数字可查率 {ratio:.0%}，低于 100% 不得作为商品"
        )
    if not (topic / "repro_minimal.py").is_file():
        problems.append(f"{topic.name}: 缺 repro_minimal.py，买家拿不到可跑的东西")
    if not manifest.get("pricing", {}).get("creem") and not manifest.get("pricing"):
        problems.append(f"{topic.name}: manifest 没有定价，无法计算合集的折扣依据")
    if check_demand:
        problems.extend(demand_gate.gate_reasons(demand_gate.evaluate(topic)))
    return problems


def find_forbidden(root: Path) -> list[Path]:
    """Anything in the article directory that would redistribute source material."""
    hits: list[Path] = []
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.suffix.lower() in FORBIDDEN_SUFFIXES:
            if path.name == "paper-manifest.json":
                continue
            hits.append(path)
    return hits


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def evidence_rows(manifest: dict) -> list[dict]:
    """Evidence as a receipt, not as a copy: URL + hash + license."""
    rows = []
    for item in manifest.get("evidence", []):
        rows.append(
            {
                "source_url": item.get("source_url"),
                "content_hash": item.get("content_hash"),
                "license_spdx": item.get("license_spdx"),
                "license_source": item.get("license_source"),
                "media_type": item.get("media_type"),
                "http_status": item.get("http_status"),
                "verified_at": item.get("verified_at"),
            }
        )
    return rows


def _commercial_hint(manifest: dict) -> str:
    """What the buyer may assume about reuse — read from the license, not guessed.

    A manifest without `commercial_allowed` used to fall through to "non-commercial",
    which silently mislabelled a CC-BY-4.0 paper. Wrong in the safe direction is
    still wrong: it tells a buyer they cannot do something they legally can.
    """
    flag = manifest.get("commercial_allowed")
    if flag is True:
        return "允许商业使用（注明来源）"
    if flag is False:
        return "非商用：仅可免费发放与评论引用"
    spdx = str(manifest.get("license_spdx") or "").strip()
    upper = spdx.upper()
    if "ARXIV-NONEXCLUSIVE" in upper:
        return "非商用：arXiv 默认许可禁止商业分发"
    if "-NC" in upper or "NONCOMMERCIAL" in upper or "NON-COMMERCIAL" in upper:
        return "非商用：仅可免费发放与评论引用"
    if upper.startswith("CC-BY-") or upper in ("MIT", "APACHE-2.0", "BSD-3-CLAUSE", "CC0-1.0"):
        return "允许商业使用（注明来源）"
    return "许可需人工确认"


def render_license(bundle: dict, papers: list[dict]) -> str:
    lic = bundle.get("license") or {}
    grant = lic.get("grant") or "personal-research"
    text = lic.get("text") or "个人研究与学习使用；不得转售、不得公开再分发源文件"
    lines = [
        f"# 许可与引用 — {bundle['title']}",
        "",
        "## 1. 本包授予你的权利",
        "",
        f"- 授权类型：`{grant}`",
        f"- 具体条款：{text}",
        "- 允许：自己阅读、在本机运行复现代码、在论文或报告中引用本包的结论并注明来源。",
        "- 不允许：转售、公开发布源文件、把本包内容整体或大段搬运到付费内容里。",
        "",
        "## 2. 本包里没有别人的东西",
        "",
        "本包**不包含**任何论文的 PDF、论文原图、或长段原文引用。证据以"
        "`URL + SHA-256 + 许可证` 的形式给出（见 `evidence/`），你可以自己下载、"
        "自己算哈希、自己核对正文里的每个数字。",
        "",
        "这意味着：你买的是**分析、复现代码与核验记录**，不是论文的替代品。"
        "读原文仍然需要去原刊或 arXiv。",
        "",
        "## 3. 各篇的原始许可（仅供你判断引用边界）",
        "",
        "| 文章 | 论文原始许可 | 说明 |",
        "|---|---|---|",
    ]
    for p in papers:
        m = p["manifest"]
        spdx = m.get("license_spdx") or "NOASSERTION"
        note = _commercial_hint(m)
        name = m.get("title") or p["slug"]
        lines.append(f"| {name} | `{spdx}` | {note} |")
    lines.extend(
        [
            "",
            "原始许可约束的是**论文本身**（原文、图表、数据），不约束本包中自写的"
            "分析文字、自绘 SVG 与自写代码。若你要把本包内容用于商业场景，"
            "请自行确认对应论文的许可条款。",
            "",
            "## 4. 免责",
            "",
            "本包不承诺任何指标可复现到小数点后任意位，也不承诺官方代码可用。"
            "文中的每个数字都标了出处与前提条件，复现结果依赖硬件、数据与实现细节。",
            "",
        ]
    )
    return "\n".join(lines)


def _venue(manifest: dict) -> str:
    """`siggraph` in the manifest is not how anyone writes it."""
    v = str(manifest.get("venue") or "").strip()
    y = str(manifest.get("year") or "").strip()
    return f"{v.upper() if v else '—'} {y}".strip()


def _demand_warning(papers: list[dict]) -> str:
    """Visible record of the risk accepted by `allow_unverified_papers`."""
    weak = [p for p in papers if p.get("demand", {}).get("status") != "VERIFIED"]
    if not weak:
        return ""
    names = "、".join(p["slug"] for p in weak)
    return (
        "> **需求验证状态：未通过**\n>\n"
        f"> 以下文章进入付费包时没有需求证据：{names}。它们通过的是质量门禁"
        "（证据溯源、零依赖复现、四道门禁），不是「有人愿意付钱」的证据。\n>\n"
        "> 本包保留它们，是因为该商品已经上架、属于既有交付；新建商品必须在"
        " `paper-manifest.json` 的 `demand.signals` 里给出 1 条购买信号或 2 条独立"
        "痛点信号。`dshpaper demand --all` 可随时核对。\n\n"
    )


def render_readme(bundle: dict, papers: list[dict], econ: dict) -> str:
    n = len(papers)
    total_lines = sum(p["audit"]["repro"]["lines"] for p in papers)
    total_asserts = sum(p["audit"]["repro"]["asserts"] for p in papers)
    total_numbers = sum(p["audit"]["numbers"]["precise_total"] for p in papers)
    traceable = sum(p["audit"]["numbers"]["traceable"] for p in papers)
    total_evidence = sum(p["audit"]["evidence"]["snapshots"] for p in papers)
    lines = [
        f"# {bundle['title']}",
        "",
        bundle.get("subtitle") or "从论文到可跑的复现代码：分析、代码、以及每个数字的出处。",
        "",
        _demand_warning(papers),
        f"本包含 **{n} 篇**深度拆解。每一篇都满足同一个标准：正文里的每个实测数字，"
        f"都能在随包给出的证据哈希上核对到。全部 **{total_numbers}** 个指标数字中，"
        f"**{traceable}** 个可追溯（{traceable / total_numbers:.0%}）。" if total_numbers else
        f"本包含 **{n} 篇**深度拆解。",
        "",
        "## 30 秒判断这份东西是否适合你",
        "",
        "适合你，如果：",
        "",
        "- 你要复现某篇论文，但不想从零啃公式和补充材料",
        "- 你想知道论文里那些漂亮数字是在什么前提下得到的",
        "- 你需要一份能直接跑的、零第三方依赖的参考实现",
        "",
        "不适合你，如果：",
        "",
        "- 你要的是论文翻译（本包不是，也不含原文）",
        "- 你要的是官方权重或官方训练代码（本包不含，也不冒充）",
        "",
        "## 包含什么",
        "",
        "```",
        f"{bundle['slug']}/",
        "├── README.md            本文件",
        "├── LICENSE.md           你能做什么、不能做什么",
        "├── articles/            长文正文（Markdown）",
        "├── repro/               可跑的复现代码 + 测试",
        "├── figures/             自绘 SVG 图解（矢量，可缩放）",
        "├── evidence/            证据收据：URL + SHA-256 + 许可证",
        "├── audit.json           数字溯源报告（逐条）",
        "└── CHECKSUMS.txt        全包文件哈希",
        "```",
        "",
        f"- 复现代码合计 **{total_lines} 行**，断言 **{total_asserts} 处**",
        f"- 证据收据 **{total_evidence} 份**，全部可自行下载复核",
        "",
        "## 每一篇",
        "",
    ]
    for p in papers:
        m = p["manifest"]
        a = p["audit"]
        ratio = a["numbers"]["trace_ratio"]
        ratio_txt = "n/a" if ratio is None else f"{ratio:.0%}"
        lines.extend(
            [
                f"### {m.get('title') or p['slug']}",
                "",
                f"- 会议：{_venue(m)}",
                f"- DOI：`{m.get('doi') or '—'}`"
                + (f"｜arXiv：`{m.get('arxiv_id')}`" if m.get("arxiv_id") else ""),
                f"- 指标数字：{a['numbers']['precise_total']} 个，可追溯 **{ratio_txt}**",
                f"- 复现代码：{a['repro']['lines']} 行 / {a['repro']['tests']} 个测试",
                *([f"- 官网：{p['meta']['project_page']}"]
                  if p["meta"].get("project_page") else []),
                "",
            ]
        )
    if econ.get("ladder"):
        lines.extend(
            [
                "## 为什么是这个价",
                "",
                f"单篇定价 ${econ.get('unit_price', 19):g}，本包 ${econ['price']:g}"
                f"（省 {econ['discount_pct']:.0f}%）。",
                "",
                "这个价格不是拍出来的，是从成本倒推的：",
                "",
                f"- 制作投入：{econ['hours_low']:g}–{econ['hours_high']:g} 人时"
                f" + {econ['tokens_m']:.1f}M token",
                f"- 折算成本：${econ['cost_low']:,.0f}–${econ['cost_high']:,.0f}"
                f"（按 ${econ['hourly_rate']:g}/h，token 占 {econ['token_share'] * 100:.1f}%）",
                f"- 本价到手：${econ['net_per_unit']:.2f}/单（{econ['platform']}）",
                f"- 回收成本需：**{econ['units_to_break_even']} 单**",
                "",
                "所以这个价格的目标不是利润，是**先证明有人愿意付钱**。",
                "",
            ]
        )
    lines.extend(
        [
            "## 怎么用",
            "",
            "```bash",
            "# 1. 跑复现（只需要 Python 3.10+，无第三方依赖）",
            "cd repro/<slug>",
            "python repro_minimal.py",
            "python -m unittest discover -s tests",
            "",
            "# 2. 核对某个数字是否真的出自原文",
            "#    打开 evidence/<slug>.json，找到对应 URL 与 sha256，自行下载后比对",
            "```",
            "",
            "## 退款与支持",
            "",
            "- 数字商品，7 天内无理由退款（以平台政策为准）",
            "- 发现问题请直接联系：附带 `audit.json` 里的条目编号，可定位到具体数字",
            "",
            f"_构建于 {date.today().isoformat()}；审计通过 {sum(1 for p in papers if p['audit']['ok'])}/{n} 篇_",
            "",
        ]
    )
    return "\n".join(lines)


def build(
    bundle_path: Path,
    out_root: Path,
    platform: str = "creem",
    price: float | None = None,
    force: bool = False,
    examples: Path = Path("examples"),
) -> dict:
    bundle = load_bundle(bundle_path)
    papers: list[dict] = []
    problems: list[str] = []
    warnings: list[str] = []
    allowed_unverified = set(bundle.get("allow_unverified_papers") or [])

    for slug in bundle["papers"]:
        topic = examples / slug
        if not topic.is_dir():
            problems.append(f"{slug}: 目录不存在")
            continue
        demand_report = demand_gate.evaluate(topic)
        demand_problems = demand_gate.gate_reasons(demand_report)
        problems.extend(check_sellable(topic, check_demand=False))
        if demand_problems and slug in allowed_unverified:
            warnings.append(
                f"{slug}: 需求未验证，但已列为已上架商品——继续维护，不视为新上架"
            )
        else:
            problems.extend(demand_problems)
        mf = topic / "paper-manifest.json"
        manifest = json.loads(mf.read_text(encoding="utf-8")) if mf.is_file() else {}
        forbidden = find_forbidden(topic)
        if forbidden:
            problems.append(
                f"{slug}: 含 {len(forbidden)} 个不允许打包的文件（"
                + "、".join(p.name for p in forbidden[:3])
                + "）——论文原件或位图不得转售"
            )
        papers.append(
            {
                "slug": slug,
                "topic": topic,
                "manifest": manifest,
                "meta": read_frontmatter(topic / "paper.md"),
                "audit": audit(topic),
                "demand": demand_report,
            }
        )

    if problems and not force:
        return {
            "status": "REFUSED",
            "reason": "NOT_SELLABLE",
            "problems": problems,
            "warnings": warnings,
            "bundle": bundle["slug"],
        }

    unit_price = 19.0
    total_unit = unit_price * len(papers)
    sale = float(price if price is not None else bundle.get("price_usd") or total_unit)
    net = take_home(sale, platform)["net"]

    econ_rows = [economics({"effort": p["audit"]["effort"], "pricing": p["manifest"].get("pricing")},
                           hourly_rate=0.0, platform=platform) for p in papers]
    cost_low = round(sum(e.get("cost_low") or 0 for e in econ_rows), 2)
    cost_high = round(sum(e.get("cost_high") or 0 for e in econ_rows), 2)
    tokens = sum(
        (p["audit"]["effort"]["compute"] or {}).get("tokens_in", 0)
        + (p["audit"]["effort"]["compute"] or {}).get("tokens_out", 0)
        for p in papers
    )
    hours_low = sum(p["audit"]["effort"]["declared"]["hours_low"] for p in papers
                    if p["audit"]["effort"]["declared"])
    hours_high = sum(p["audit"]["effort"]["declared"]["hours_high"] for p in papers
                     if p["audit"]["effort"]["declared"])
    rates = [p["audit"]["effort"]["declared"]["hourly_rate"] for p in papers
             if p["audit"]["effort"]["declared"]]
    econ = {
        "platform": platform,
        "price": sale,
        "unit_price": unit_price,
        "compare_at": total_unit,
        "discount_pct": round((1 - sale / total_unit) * 100, 1) if total_unit else 0.0,
        "net_per_unit": net,
        "cost_low": cost_low,
        "cost_high": cost_high,
        "hours_low": hours_low,
        "hours_high": hours_high,
        "tokens_m": tokens / 1e6,
        "hourly_rate": rates[0] if rates else 0.0,
        "token_share": round(
            sum(e.get("token_cost") or 0 for e in econ_rows) / cost_high, 3
        ) if cost_high else 0.0,
        "units_to_break_even": int(-(-cost_high // net)) if net else None,
        "ladder": {p: int(-(-cost_high // take_home(p, platform)["net"])) for p in (9, 19, 29, 49)},
    }

    root = out_root / bundle["slug"]
    if root.exists() and any(root.iterdir()):
        return {
            "status": "REFUSED",
            "reason": "OUTPUT_EXISTS",
            "path": root.as_posix(),
            "hint": "该目录已有内容。删掉它，或用 --out 指向别处——打包工具不替你删文件。",
            "warnings": warnings,
        }
    root.mkdir(parents=True, exist_ok=True)

    _write(root / "README.md", render_readme(bundle, papers, econ))
    _write(root / "LICENSE.md", render_license(bundle, papers))

    for p in papers:
        slug = p["slug"]
        text = (p["topic"] / "paper.md").read_text(encoding="utf-8")
        _write(root / "articles" / f"{slug}.md", text)

        repro_dir = root / "repro" / slug
        repro_dir.mkdir(parents=True, exist_ok=True)
        for rel in ("repro_minimal.py",):
            src = p["topic"] / rel
            if src.is_file():
                _write(repro_dir / rel, src.read_text(encoding="utf-8"))
        tests_src = p["topic"] / "tests"
        if tests_src.is_dir():
            for t in sorted(tests_src.glob("*.py")):
                _write(repro_dir / "tests" / t.name, t.read_text(encoding="utf-8"))

        fig_src = p["topic"] / "assets"
        if fig_src.is_dir():
            for f in sorted(fig_src.rglob("*.svg")):
                _write(root / "figures" / slug / f.name, f.read_text(encoding="utf-8"))

        _write(
            root / "evidence" / f"{slug}.json",
            json.dumps(
                {
                    "paper_uid": p["manifest"].get("paper_uid"),
                    "note": "证据收据：本包不转售论文原件，只给出可自行复核的位置与哈希",
                    "items": evidence_rows(p["manifest"]),
                },
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            + "\n",
        )

    _write(
        root / "audit.json",
        json.dumps(
            {
                "built_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                "economics": econ,
                "papers": [
                    {k: v for k, v in p["audit"].items() if k != "effort"} for p in papers
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
    )

    files = sorted(f for f in root.rglob("*") if f.is_file())
    checks = [f"{sha256_file(f)}  {f.relative_to(root).as_posix()}" for f in files]
    _write(root / "CHECKSUMS.txt", "\n".join(checks) + "\n")

    zip_path = out_root / f"{bundle['slug']}-{date.today().isoformat()}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(root.rglob("*")):
            if not f.is_file():
                continue
            info = zipfile.ZipInfo(f"{bundle['slug']}/{f.relative_to(root).as_posix()}")
            info.date_time = (1980, 1, 1, 0, 0, 0)
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, f.read_bytes())

    listing = render_listing(bundle, papers, econ)
    _write(out_root / bundle["slug"] / "listing.md", listing)

    return {
        "status": "OK",
        "bundle": bundle["slug"],
        "path": root.as_posix(),
        "zip": zip_path.as_posix(),
        "zip_bytes": zip_path.stat().st_size,
        "files": len(files) + 1,
        "papers": [p["slug"] for p in papers],
        "economics": econ,
        "problems": problems,
        "warnings": warnings,
    }


def render_storefront(bundle: dict, papers: list[dict], econ: dict) -> str:
    """English copy, field by field, for a Gumroad product page.

    The reader here is a SIGGRAPH person who followed a store link, not a Chinese
    reader who followed a blog post — so this block is English even though the
    articles inside are Chinese, and it says so in the copy. A buyer who finds
    that out after paying is a refund plus a one-star review.
    """
    nums = " and ".join(str(p["audit"]["numbers"]["precise_total"]) for p in papers)
    locs = " and ".join(str(p["audit"]["repro"]["lines"]) for p in papers)
    tests = sum(p["audit"]["repro"]["tests"] for p in papers)
    figs = sum(len(list((p["topic"] / "assets").glob("*.svg"))) for p in papers)
    fig_line = (
        f"- {figs} hand-drawn SVG diagrams (vector, not bitmaps)\n" if figs else ""
    )
    titles = "\n".join(
        f"- **{p['manifest'].get('title') or p['slug']}** — "
        f"{p['audit']['numbers']['precise_total']} metric numbers, "
        f"{p['audit']['repro']['lines']} lines of dependency-free Python, "
        f"{p['audit']['repro']['tests']} tests"
        for p in papers
    )
    return f"""## Gumroad 商品页字段（英文，可直接粘贴）

### Product name

SIGGRAPH 2026 Repro Kit #1 — {len(papers)} Papers, Every Number Traced

### Short blurb

Two SIGGRAPH 2026 papers taken apart: code that runs with zero dependencies, and a receipt for every metric number in the text.

### Description

Most paper explainers paraphrase the abstract. This kit does three other things.

**1. A breakdown in four passes.** Each paper gets four sections: the 30-second version, how the mechanism actually works (with diagrams), how to reproduce the numbers, and what breaks when you ship it.

**2. Code that runs in one command.** `python repro_minimal.py` — no pip install, no GPU, no model download. {locs} lines total, {tests} unit tests, rebuilding each paper's core mechanism at toy scale and asserting the invariants that make it work.

**3. A receipt for every metric number.** {nums} numbers in total, each matched against a snapshot of the source that we actually stored. `evidence/*.json` gives you the URL and the SHA-256 — download the file yourself and diff. Nothing here asks to be taken on trust, including our own claims: `audit.json` also lists what we could **not** verify.

**What is inside**

{titles}
{fig_line}- `audit.json` — the full provenance report, failures included
- `CHECKSUMS.txt` — every file hashed

**What is not inside**

- The papers themselves. No PDF, no figures lifted from the papers — only links and hashes.
- Official weights or training code. This is not a model replica.
- Any claim of reproducing SOTA numbers.

**Honest limits**

- The two articles are written in Simplified Chinese. The code, diagrams and audit are language-neutral.
- The reproduction is toy-scale: it rebuilds the mechanism, it does not retrain the model.
- If you need English prose, **do not buy this yet** — send a note instead, and I will know what to build next.

**Why ${econ['price']:g} instead of ${econ['compare_at']:g}**

Bought separately the two papers come to ${econ['compare_at']:g}. The kit is ${econ['price']:g} because delivering the second one costs nothing — and because the point of this first edition is to find out whether anyone wants it at all.

### Tags

3d-reconstruction, mesh-generation, paper-explained, python, siggraph

### Refund policy

7 days, no questions, if the code does not run on your machine. Send the `audit.json` entry id and I will fix it or refund it.

### License terms

Personal research and study. Cite the source when you quote a conclusion. No resale, no public redistribution of the source files.

### Thank-you note

Start here: unzip, then `cd repro/<paper>/ && python repro_minimal.py`. If anything fails, reply to this receipt with the error and your OS.

## Gumroad 上架顺序（人工，约 20 分钟）

1. Settings → Payments → **Payout method 选 PayPal**：这是提现出口，也是大陆唯一通道
2. Verification 填真实 China 地址 + 身份证/护照。**不要**改成美国地址去走银行打款——换国家会没收该国专属未付余额，提现审核必查证件
3. **PayPal Connect 是另一处设置**（买家结账选项，需累计 $100 + 已成功提现一次）：没开通不影响提现，别搞混
4. 商品页按上面几节粘贴：name → blurb → description → 价格 ${econ['price']:g} → 上传 zip → tags
5. 用「预览」自己走一遍结账（不付款），确认文件确实能下载

## 首发 7 天监测（只记 4 个数）

| 天 | 访问 | 到结账页 | 成交 | 退款 |
|---|---|---|---|---|
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |
| 4 | | | | |
| 5 | | | | |
| 6 | | | | |
| 7 | | | | |

判定规则写在前头，免得事后给自己找理由：

- 7 天 0 访问 → 渠道问题，不是产品问题。别改文案，去加渠道
- 有访问 0 成交 → 改定位或价格，不是改代码
- 有 1 单成交 → 找这一个人问「你为什么买」，把他原话抄进商品页
"""


def render_listing(bundle: dict, papers: list[dict], econ: dict) -> str:
    p = PLATFORMS[econ["platform"]]
    bullets = "\n".join(
        f"- **{p_['manifest'].get('title') or p_['slug']}** — "
        f"{p_['audit']['numbers']['precise_total']} 个指标数字全部可溯源，"
        f"{p_['audit']['repro']['lines']} 行零依赖复现代码"
        for p_ in papers
    )
    head = f"""# 上架物料 — {bundle['title']}

- 定价：{p['currency']} {econ['price']:.2f}（单篇 ${econ['unit_price']:g}，省 {econ['discount_pct']:.0f}%）
- 到手：${econ['net_per_unit']:.2f}（{p['name']}）
- 回本：{econ['units_to_break_even']} 单

## 标题

{bundle['title']}

## 短描述

{bundle.get('subtitle') or '从论文到可跑的复现代码：分析、代码、以及每个数字的出处。'}

## 详情

{bullets}

## 不包含

- 论文 PDF 或原图（只给证据哈希，你自己下载核对）
- 官方权重或官方训练代码

"""
    mid = render_storefront(bundle, papers, econ) if econ["platform"] == "gumroad" else ""
    tail = """## 上架前检查

- [ ] KYC 与提现路径已验证
- [ ] `CHECKSUMS.txt` 与 zip 内容一致
- [ ] 已确认包内无论文原件（`dshpaper package` 会拒绝打包这类文件）
"""
    return _demand_warning(papers) + head + mid + tail


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dshpaper package", description="build a sellable bundle")
    parser.add_argument("--bundle", required=True, help="bundle definition JSON")
    parser.add_argument("--out", default="dist", help="output root (default: dist)")
    parser.add_argument("--platform", default="creem", choices=sorted(PLATFORMS))
    parser.add_argument("--price", type=float, help="override bundle price")
    parser.add_argument("--force", action="store_true", help="package even if checks fail")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    result = build(
        Path(args.bundle), Path(args.out), args.platform, args.price, args.force
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result["status"] != "OK":
        print(f"拒绝打包：{result['reason']}")
        for p in result["problems"]:
            print(f"  - {p}")
        for w in result.get("warnings", []):
            print(f"  ! {w}")
    else:
        for w in result.get("warnings", []):
            print(f"警告：{w}")
        e = result["economics"]
        print(f"打包完成：{result['path']}")
        print(f"  zip       {result['zip']}（{result['zip_bytes'] / 1024:.0f} KB，{result['files']} 个文件）")
        print(f"  定价      ${e['price']:g}（单篇 ${e['unit_price']:g}，省 {e['discount_pct']:.0f}%）")
        print(f"  到手      ${e['net_per_unit']:.2f}/单")
        print(f"  回本      {e['units_to_break_even']} 单")
        print(f"  成本      ${e['cost_low']:,.0f}–${e['cost_high']:,.0f}"
              f"（{e['hours_low']:g}–{e['hours_high']:g} 人时 + {e['tokens_m']:.1f}M token）")
    return 0 if result["status"] == "OK" else 4


if __name__ == "__main__":
    sys.exit(main())
