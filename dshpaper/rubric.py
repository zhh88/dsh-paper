#!/usr/bin/env python3
"""Rubric engine: one data-driven acceptance standard for every paper.

`templates/rubric.json` is the single source of truth. Three consumers share it:

    dshpaper check      human-facing acceptance for one topic
    dshpaper new        scaffold a topic that states exactly what is missing
    dshpaper agent      feed the failing rules back to the model for repair

Rule types (all evaluated against one topic directory):

    exists         {"path": "paper.md"}
    contains_all   {"file": "paper.md", "values": ["..."]}
    contains_any   {"files": ["a.md","b.md"], "values": ["..."]}
    regex          {"file": "paper.md", "pattern": "^discipline:\\s*(\\S+)"}
    stdlib_imports {"file": "repro_minimal.py", "allow": [...]}
    run_script     {"file": "repro_minimal.py", "timeout": 120}
    unittest       {"dir": "tests", "timeout": 120}

Adding a discipline means editing JSON, not Python.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_RUBRIC = Path(__file__).resolve().parents[1] / "templates" / "rubric.json"

#: keywords kept from the minimal-reproduction stdout for the run record
RECORD_KEYWORDS = ("残差", "===", "检出", "区间", "断言", "PSNR", "CD", "HD")


@dataclass
class Result:
    ok: bool
    message: str
    rule_id: str
    #: machine-readable hint the repair loop can act on
    hint: str = ""
    #: raw process output, kept for _verification.md (never serialized)
    output: str = ""


@dataclass
class Report:
    topic: Path
    discipline: str
    raw_discipline: str = ""
    results: list[Result] = field(default_factory=list)
    stdout_tail: str = ""
    test_tail: str = ""

    @property
    def failed(self) -> list[Result]:
        return [r for r in self.results if not r.ok]

    @property
    def passed(self) -> list[Result]:
        return [r for r in self.results if r.ok]

    @property
    def ok(self) -> bool:
        return not self.failed

    def to_dict(self) -> dict:
        return {
            "topic": str(self.topic),
            "discipline": self.discipline,
            "raw_discipline": self.raw_discipline,
            "total": len(self.results),
            "failed": len(self.failed),
            "passed": len(self.passed),
            "ok": self.ok,
            "results": [
                {"id": r.rule_id, "ok": r.ok, "message": r.message, "hint": r.hint}
                for r in self.results
            ],
        }


def load_rubric(path: str | Path | None = None) -> dict:
    p = Path(path) if path else DEFAULT_RUBRIC
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _read(topic: Path, rel: str) -> str:
    f = topic / rel
    if not f.is_file():
        return ""
    return f.read_text(encoding="utf-8", errors="ignore")


def detect_discipline(topic: Path, rubric: dict) -> tuple[str, str]:
    """Return (canonical, raw). Unknown values fall back to the default type."""
    m = re.search(r"^discipline:\s*(\S+)", _read(topic, "paper.md"), re.M)
    raw = m.group(1).strip("\"'").lower() if m else rubric.get("default_discipline", "generic")
    canonical = rubric.get("aliases", {}).get(raw, raw)
    if canonical not in rubric["disciplines"]:
        canonical = rubric.get("default_discipline", "generic")
    return canonical, raw


def compose_rules(rubric: dict, discipline: str) -> list[dict]:
    """Common skeleton + discipline rules + shared tail, in evaluation order."""
    common = rubric["common"]
    rules: list[dict] = []

    for name in common["files"]:
        rules.append({"id": f"exists_{name}", "type": "exists", "path": name,
                      "message": f"存在 {name}", "hint": f"创建 {name}"})
    rules.append({"id": "exists_test_core", "type": "exists", "path": common["test_file"],
                  "message": f"存在 {common['test_file']}", "hint": "至少写一个 unittest 用例"})

    for idx, sec in enumerate(common["sections"], 1):
        rules.append({"id": f"section_{idx}", "type": "contains_all", "file": "paper.md",
                      "values": [sec], "message": f"长文含「{sec.strip()}」",
                      "hint": f"在 paper.md 补上「{sec}」一节"})

    rules.extend(rubric["disciplines"][discipline]["rules"])

    rules.append({"id": "stdlib_only", "type": "stdlib_imports", "file": common["script"],
                  "allow": common["stdlib_allow"]})
    rules.append({"id": "run_repro", "type": "run_script", "file": common["script"], "timeout": 120})
    rules.append({"id": "unit_tests", "type": "unittest", "dir": common["test_dir"], "timeout": 120})
    rules.append({"id": "colab_badge", "type": "contains_all", "file": "repo-README.md",
                  "values": [common["colab_badge"]], "message": "Colab badge 存在",
                  "hint": "在 repo-README.md 顶部加 Colab badge"})
    for platform in common["platforms"]:
        rules.append({"id": f"dist_{platform}", "type": "contains_all", "file": "distribution-kit.md",
                      "values": [platform], "message": f"分发物料含 {platform}",
                      "hint": f"在 distribution-kit.md 补 {platform} 版本"})
    rules.append({"id": "utm", "type": "contains_any",
                  "files": ["distribution-kit.md", "paper.md"], "values": [common["utm_token"]],
                  "message": "引流链接带 UTM", "hint": "所有外链带 utm_source/utm_campaign"})
    return rules


def _eval_rule(rule: dict, topic: Path) -> Result:
    kind = rule["type"]
    rid = rule["id"]
    hint = rule.get("hint", "")

    if kind == "exists":
        ok = (topic / rule["path"]).exists()
        return Result(ok, rule.get("message", f"存在 {rule['path']}"), rid, hint)

    if kind == "contains_all":
        text = _read(topic, rule["file"])
        missing = [v for v in rule["values"] if v not in text]
        ok = not missing
        msg = rule.get("message") or "、".join(rule["values"])
        detail = f"（缺：{'、'.join(missing[:3])}）" if missing else ""
        return Result(ok, f"{msg}{detail}", rid,
                      hint or (f"在 {rule['file']} 补：{', '.join(missing)}" if missing else ""))

    if kind == "contains_any":
        text = "\n".join(_read(topic, f) for f in rule["files"])
        ok = any(v in text for v in rule["values"])
        return Result(ok, rule.get("message") or "或".join(rule["values"]), rid,
                      hint or ("" if ok else f"至少写一条：{' / '.join(rule['values'])}"))

    if kind == "regex":
        ok = re.search(rule["pattern"], _read(topic, rule["file"]), re.M) is not None
        return Result(ok, rule.get("message", f"{rule['file']} 匹配 {rule['pattern']}"), rid, hint)

    if kind == "stdlib_imports":
        src = _read(topic, rule["file"])
        imported = re.findall(r"^\s*(?:from|import)\s+([A-Za-z_]\w*)", src, re.M)
        bad = sorted({n for n in imported if n not in set(rule["allow"])})
        return Result(not bad, f"L0 零依赖（无第三方 import）{bad if bad else ''}", rid,
                      hint or (f"从 {rule['file']} 删掉非标准库 import：{bad}" if bad else ""))

    if kind == "run_script":
        target = topic / rule["file"]
        if not target.is_file():
            return Result(False, "L0 最小复现跑通且有输出", rid, f"缺少 {rule['file']}")
        try:
            proc = subprocess.run(
                [sys.executable, str(target)], capture_output=True, text=True,
                cwd=str(topic), timeout=int(rule.get("timeout", 120)),
            )
        except Exception as exc:  # noqa: BLE001
            return Result(False, f"L0 运行异常: {exc}", rid, "修 repro_minimal.py 的运行时错误")
        ok = proc.returncode == 0 and bool(proc.stdout.strip())
        return Result(ok, "L0 最小复现跑通且有输出", rid,
                      hint or ("" if ok else "repro_minimal.py 退出码非 0 或没有 stdout"),
                      output=proc.stdout)

    if kind == "unittest":
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", rule.get("dir", "tests")],
                capture_output=True, text=True, cwd=str(topic),
                timeout=int(rule.get("timeout", 120)),
            )
        except Exception as exc:  # noqa: BLE001
            return Result(False, f"测试运行异常: {exc}", rid, "")
        ok = proc.returncode == 0
        tail = proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else ""
        return Result(ok, "核心测试全部通过", rid, "" if ok else "修 tests/ 下失败的用例", output=tail)

    return Result(False, f"未知规则类型: {kind}", rid, "")


def evaluate(topic: str | Path, rubric_path: str | Path | None = None) -> Report:
    """Run every applicable rule; never raises on a missing file."""
    t = Path(topic)
    if not t.is_absolute():
        t = (Path.cwd() / t).resolve()
    rubric = load_rubric(rubric_path)
    canonical, raw = detect_discipline(t, rubric)

    report = Report(topic=t, discipline=canonical, raw_discipline=raw)
    for rule in compose_rules(rubric, canonical):
        res = _eval_rule(rule, t)
        report.results.append(res)
        if rule["type"] == "run_script" and res.ok and not report.stdout_tail:
            report.stdout_tail = summarize_lines(res.output)
        if rule["type"] == "unittest":
            report.test_tail = res.output
    return report


def summarize_lines(stdout: str, keywords: tuple[str, ...] = RECORD_KEYWORDS) -> str:
    return "\n".join(line for line in stdout.splitlines() if any(k in line for k in keywords))


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        prog="dshpaper rubric",
        description="evaluate one topic against templates/rubric.json",
    )
    parser.add_argument("--topic", required=True)
    parser.add_argument("--rubric", default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    rep = evaluate(args.topic, args.rubric)
    if args.json:
        print(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"discipline = {rep.discipline}")
        for r in rep.results:
            print(f"  [{'PASS' if r.ok else 'FAIL'}] {r.message}")
        print(f"共计 {len(rep.results)} 项，失败 {len(rep.failed)} 项。")
    return 0 if rep.ok else 1


if __name__ == "__main__":
    sys.exit(main())
