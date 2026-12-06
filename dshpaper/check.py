#!/usr/bin/env python3
"""Structural acceptance for one topic directory (zero third-party deps).

Usage:
    dshpaper check --topic examples/vio-fusion

The rules live in `templates/rubric.json` — this module only prints them and
writes `_verification.md`. Adding a discipline is a JSON edit, not a code edit.
Exit 0 = all green, 1 = something missing.
"""

import argparse
import json
import sys
from pathlib import Path

from . import rubric
from .contract import write_text_lf


def run(topic_arg: str, *, write_record: bool = True) -> int:
    topic = Path(topic_arg)
    if not topic.is_absolute():
        topic = Path.cwd() / topic
    topic = topic.resolve()

    print(f"=== dsh-paper check: {topic} ===\n")

    report = rubric.evaluate(topic)
    label = rubric.load_rubric()["disciplines"][report.discipline].get("label", "")
    print(f"篇章类型 discipline = {report.raw_discipline} — {label}\n")

    print("检查结果：")
    for r in report.results:
        print(f"  [{'PASS' if r.ok else 'FAIL'}] {r.message}")

    if report.failed:
        print("\n未通过项的处理提示：")
        for r in report.failed:
            print(f"  - {r.rule_id}: {r.hint or r.message}")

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
            + f"- 命令：`dshpaper check --topic {topic.name}`\n"
            f"- 验收 rubric：`templates/rubric.json`（{report.discipline}）\n\n"
            "## L0 关键输出\n\n```\n" + report.stdout_tail + "\n```\n\n"
            "## 测试\n\n```\n" + report.test_tail + "\n```\n",
        )

    print(f"\n共计 {len(report.results)} 项，失败 {len(report.failed)} 项。")
    if write_record:
        print(f"实跑记录已写入 {verification}")
    return 0 if report.ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dshpaper check", description=__doc__)
    parser.add_argument("--topic", required=True, help="topic directory, e.g. examples/vio-fusion")
    parser.add_argument("--no-record", action="store_true", help="do not write _verification.md")
    args = parser.parse_args(argv)
    return run(args.topic, write_record=not args.no_record)


if __name__ == "__main__":
    sys.exit(main())
