#!/usr/bin/env python3
"""Structural acceptance for one topic directory (zero third-party deps).

Usage:
    dshpaper check --topic examples/vio-fusion

Checks: directory layout, four-section article structure, reproduction README
badging, zero-dependency minimal reproduction, core tests passing, discipline
specific claims (noise model / metrics / generative boundaries), distribution
kit completeness. Exit 0 = all green, 1 = something missing.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from .contract import write_text_lf

DISCIPLINE_HINTS = {
    "registration": "配准 / 估计类：逆变换真值 + 残差与噪声分离",
    "estimation": "配准 / 估计类：逆变换真值 + 残差与噪声分离",
    "rendering": "渲染 / 重建类：指标定义 + 场景前提 + 硬件声明",
    "reconstruction": "渲染 / 重建类：指标定义 + 场景前提 + 硬件声明",
    "generative": "生成类：输入条件 + 无官方代码边界 + 消融与局限性",
    "generative-reconstruction": "生成类：输入条件 + 无官方代码边界 + 消融与局限性",
}


def check(cond, msg, results):
    results.append((bool(cond), msg))
    return bool(cond)


def run(topic_arg: str, *, write_record: bool = True) -> int:
    topic = Path(topic_arg)
    if not topic.is_absolute():
        topic = Path.cwd() / topic
    topic = topic.resolve()
    results: list[tuple[bool, str]] = []

    print(f"=== dsh-paper check: {topic} ===\n")

    # 1. 结构完整性
    required = ["paper.md", "repo-README.md", "distribution-kit.md", "repro_minimal.py"]
    for name in required:
        check((topic / name).exists(), f"存在 {name}", results)

    check((topic / "tests" / "test_core.py").exists(), "存在 tests/test_core.py", results)

    # 2. 长文四段结构（所有篇章通用）
    paper = (topic / "paper.md").read_text(encoding="utf-8", errors="ignore")
    for sec in [
        "## 1. 30 秒看懂",
        "## 2. 核心原理图解",
        "## 3. 关键算法与代码复现",
        "## 4. 工程落地与移动端应用联想",
    ]:
        check(sec in paper, f"长文含「{sec.strip()}」", results)

    # 3. 纪律关键词（按 discipline 分支）
    m = re.search(r"^discipline:\s*(\S+)", paper, re.M)
    discipline = m.group(1).strip("\"'").lower() if m else "registration"
    print(f"篇章类型 discipline = {discipline} — {DISCIPLINE_HINTS.get(discipline, '未登记类型')}\n")

    if discipline in ("registration", "estimation"):
        check("noise_model:" in paper, "长文含 noise_model 字段", results)
        check("逆变换" in paper, "长文声明逆变换生成真值", results)
        check("控制点噪声" in paper and "残差" in paper, "长文区分残差与噪声", results)
        check("apply(c, d)" in paper or "apply (c, d)" in paper, "apply 签名为 (c, d)", results)
    elif discipline in ("rendering", "reconstruction"):
        check("metrics:" in paper, "长文含 metrics 指标定义字段", results)
        check("scenario:" in paper, "长文含 scenario 场景前提字段", results)
        check("1080p" in paper and "30 FPS" in paper, "引用 1080p ≥30 FPS 论文指标", results)
        check("RTX 2080" in paper, "标注论文硬件条件", results)
        check("不代表" in paper, "声明指标不代表任意硬件", results)
    elif discipline in ("generative", "generative-reconstruction"):
        check("前提声明" in paper or "输入条件" in paper, "长文声明指标的输入条件", results)
        check("无官方代码" in paper or "没有官方" in paper, "长文声明无官方代码事实", results)
        check(
            "不代表论文训练模型" in paper or "非训练模型" in paper,
            "长文区分机制复现与模型复现",
            results,
        )
        check("消融" in paper, "长文引用消融实验", results)
        check("局限性" in paper or "limitations" in paper.lower(), "长文引用局限性", results)
        check("assets/fig" in paper, "长文引用自绘素材", results)

    # 4. 零依赖检查（import 白名单）
    minimal = (topic / "repro_minimal.py").read_text(encoding="utf-8", errors="ignore")
    imported = re.findall(r"^\s*(?:from|import)\s+([A-Za-z_]\w*)", minimal, re.M)
    stdlib_ok = {
        "cmath", "math", "sys", "os", "json", "random", "statistics",
        "pathlib", "itertools", "argparse", "__future__", "collections",
        "dataclasses", "typing", "functools", "re", "hashlib", "textwrap",
    }
    bad = sorted({name for name in imported if name not in stdlib_ok})
    check(not bad, f"L0 零依赖（无第三方 import）{bad if bad else ''}", results)

    # 5. 跑最小复现
    record = ""
    try:
        proc = subprocess.run(
            [sys.executable, str(topic / "repro_minimal.py")],
            capture_output=True, text=True, timeout=120, cwd=str(topic),
        )
        ok = proc.returncode == 0 and bool(proc.stdout.strip())
        check(ok, "L0 最小复现跑通且有输出", results)
        if ok:
            keywords = ("残差", "===", "检出", "区间", "量化格心", "断言")
            record = "\n".join(
                line for line in proc.stdout.splitlines() if any(k in line for k in keywords)
            )
    except Exception as exc:  # noqa: BLE001
        check(False, f"L0 运行异常: {exc}", results)

    # 6. 跑核心测试（unittest 标准库）
    test_tail = ""
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
            capture_output=True, text=True, timeout=120, cwd=str(topic),
        )
        check(proc.returncode == 0, "核心测试全部通过", results)
        test_tail = proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else ""
    except Exception as exc:  # noqa: BLE001
        check(False, f"测试运行异常: {exc}", results)

    # 7. 复现 README badge 与指标声明
    rreadme = (topic / "repo-README.md").read_text(encoding="utf-8", errors="ignore")
    check("colab.research.google.com/assets/colab-badge.svg" in rreadme, "Colab badge 存在", results)
    if discipline in ("registration", "estimation"):
        check("噪声" in rreadme and "残差" in rreadme, "README 声明噪声与残差", results)
    elif discipline in ("rendering", "reconstruction"):
        check("PSNR" in rreadme or "FPS" in rreadme, "README 声明评测指标", results)
    else:
        check("HD" in rreadme and "CD" in rreadme, "README 声明重建评测指标", results)
        check("无官方代码" in rreadme or "没有官方" in rreadme, "README 声明无官方代码", results)

    # 8. 分发物料
    dist = (topic / "distribution-kit.md").read_text(encoding="utf-8", errors="ignore")
    for platform in ["X / GitHub", "知乎", "小红书", "B站"]:
        check(platform in dist, f"分发物料含 {platform}", results)
    check("utm_" in dist or "utm_" in paper, "引流链接带 UTM", results)

    # 输出
    print("检查结果：")
    failed = 0
    for ok, msg in results:
        print(f"  [{'PASS' if ok else 'FAIL'}] {msg}")
        if not ok:
            failed += 1

    uid_line = ""
    manifest_path = topic / "paper-manifest.json"
    if manifest_path.exists():
        try:
            uid = str(json.loads(manifest_path.read_text(encoding="utf-8")).get("paper_uid") or "")
            if uid:
                uid_line = f"- paper_uid：`{uid}`\n"
        except (OSError, json.JSONDecodeError):
            uid_line = ""

    verification = topic / "_verification.md"
    if write_record:
        write_text_lf(
            verification,
            "# 端到端实跑记录（自动生成）\n\n"
            "- 时间：本地验收\n"
            f"- Python：{sys.version.split()[0]}\n"
            + uid_line
            + f"- 命令：`dshpaper check --topic {topic.name}`\n\n"
            "## L0 关键输出\n\n```\n" + record + "\n```\n\n"
            "## 测试\n\n```\n" + test_tail + "\n```\n",
        )

    print(f"\n共计 {len(results)} 项，失败 {failed} 项。")
    if write_record:
        print(f"实跑记录已写入 {verification}")
    return 0 if failed == 0 else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dshpaper check", description=__doc__)
    parser.add_argument("--topic", required=True, help="topic directory, e.g. examples/vio-fusion")
    parser.add_argument("--no-record", action="store_true", help="do not write _verification.md")
    args = parser.parse_args(argv)
    return run(args.topic, write_record=not args.no_record)


if __name__ == "__main__":
    sys.exit(main())
