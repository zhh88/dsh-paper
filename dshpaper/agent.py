#!/usr/bin/env python3
"""Local agent loop: rubric failures → draft → predicted gate result.

    dshpaper agent run --topic examples/nexus-mesh-diffusion --model qwen3:14b

Design constraints that are not negotiable:

1. **The model never edits paper.md.** It writes a draft into
   `agent/drafts/<slug>/round-N.md`; a human merges or rejects it.
2. **Nothing claims to be verified.** The report is explicit that a structural
   rubric pass is not a factual check — the four gates in `dshpaper verify` are
   what a claim has to survive.
3. **Offline only.** Talks to Ollama's local `/api/chat`; no cloud key, no
   network egress beyond 127.0.0.1.

Exit codes: 0 = draft produced and predicted clean, 1 = draft produced but rules
still failing, 2 = the model endpoint is unreachable.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from . import rubric
from .contract import write_text_lf

DEFAULT_HOST = "http://127.0.0.1:11434"

#: failures a language model cannot honestly fix — they need real code
NON_TEXT_RULES = {"run_repro", "unit_tests", "stdlib_only"}
SYSTEM = (
    "你是一名严格的技术编辑，负责把顶刊论文拆解长文补到可以过结构审查。"
    "你只输出 Markdown 片段，不写解释、不写代码块围栏、不重复已有段落。"
    "绝对禁止编造实验数字、DOI、作者或结论；缺少事实时写「待核实：<需要查什么>」。"
)


def _chat(host: str, model: str, system: str, user: str, *, max_tokens: int = 1200,
          timeout: int = 600, temperature: float = 0.2) -> dict:
    """One non-streaming turn against Ollama's native chat API."""
    payload = json.dumps({
        "model": model,
        "stream": False,
        "think": False,  # qwen3 只在原生接口的 think 字段上认这个开关
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "options": {"temperature": temperature, "num_predict": max_tokens},
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{host.rstrip('/')}/api/chat", data=payload,
        headers={"Content-Type": "application/json"}, method="POST",
    )
    started = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    data["_elapsed_s"] = round(time.time() - started, 2)
    return data


def _build_prompt(topic: Path, report: rubric.Report, label: str, previous: str = "") -> str:
    paper = (topic / "paper.md").read_text(encoding="utf-8", errors="ignore")
    excerpt = paper[:6000]
    fails = "\n".join(
        f"- [{r.rule_id}] {r.message}\n  处理提示：{r.hint or '按标题补写'}"
        for r in report.failed if r.rule_id not in NON_TEXT_RULES
    ) or "（无）"
    prev = f"\n## 上一轮草稿（需要在此基础上补齐，不要重复）\n\n{previous[:3000]}\n" if previous else ""
    return (
        f"论文类型：{label}\n\n"
        f"## 当前 paper.md\n\n```markdown\n{excerpt}\n```\n\n"
        f"## 未通过的验收项（{len(report.failed)} 项）\n\n{fails}\n"
        f"{prev}\n"
        "## 任务\n\n"
        "只针对上面未通过的项目，输出可以直接追加到 paper.md 末尾的 Markdown 片段。"
        "不要重写已经通过的段落，不要输出 front matter，不要输出解释。"
        "涉及具体数字时只能写「待核实」并注明要查什么，禁止编数字。"
        "不要写「运行结果」「测试结果」这类需要真的跑代码才能知道的段落。"
    )


def _strip_fence(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        lines = t.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        t = "\n".join(lines).strip()
    return t


def _predict(topic: Path, draft: str) -> rubric.Report:
    """Evaluate a throwaway copy with the draft appended — never touch the real paper."""
    tmp = Path(tempfile.mkdtemp(prefix="dsh-draft-"))
    try:
        work = tmp / topic.name
        shutil.copytree(topic, work)
        paper = (work / "paper.md").read_text(encoding="utf-8", errors="ignore")
        write_text_lf(work / "paper.md", paper + "\n\n<!-- agent-draft -->\n" + draft + "\n")
        return rubric.evaluate(work)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run(topic_arg: str, *, model: str = "qwen3:14b", rounds: int = 2, host: str = DEFAULT_HOST,
        max_tokens: int = 1200, dry_run: bool = False, timeout: int = 600) -> int:
    topic = Path(topic_arg)
    if not topic.is_absolute():
        topic = (Path.cwd() / topic).resolve()
    if not (topic / "paper.md").is_file():
        print(f"不是话题目录：{topic}", file=sys.stderr)
        return 2

    slug = topic.name
    rubric_cfg = rubric.load_rubric()
    report = rubric.evaluate(topic)
    label = rubric_cfg["disciplines"][report.discipline].get("label", "")

    print(f"=== dshpaper agent: {slug} ===")
    print(f"model={model}  discipline={report.discipline}  "
          f"rubric={len(report.passed)}/{len(report.results)} 失败={len(report.failed)}")

    if report.ok:
        print("结构门禁已全绿，没有需要补的。真正的判定在 dshpaper verify 的四道门。")
        return 0

    text_gaps = [r for r in report.failed if r.rule_id not in NON_TEXT_RULES]
    code_gaps = [r for r in report.failed if r.rule_id in NON_TEXT_RULES]
    if not text_gaps:
        print("\n剩下的缺口都需要真的写代码或补文件，模型帮不上：")
        for r in code_gaps:
            print(f"  [ ] {r.rule_id}: {r.hint or r.message}")
        return 1
    if code_gaps:
        print("需要人工写代码的缺口（不进模型上下文）：" +
              ", ".join(r.rule_id for r in code_gaps))

    prompt = _build_prompt(topic, report, label)
    if dry_run:
        print("\n--- dry run: 只打印首轮 prompt，不调用模型 ---\n")
        print(prompt)
        return 0

    out_dir = Path("agent") / "drafts" / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    started = datetime.now(timezone.utc)
    history = []
    previous = ""
    predicted = report

    for n in range(1, rounds + 1):
        body = _build_prompt(topic, report, label, previous) if n > 1 else prompt
        try:
            resp = _chat(host, model, SYSTEM, body, max_tokens=max_tokens, timeout=timeout)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"\n模型端点不可用（{host}）：{exc}", file=sys.stderr)
            print("先确认 `ollama serve` 在跑、`ollama list` 里有该模型。", file=sys.stderr)
            return 2

        draft = _strip_fence(resp.get("message", {}).get("content", ""))
        if not draft:
            print(f"第 {n} 轮没有产出内容，停止。", file=sys.stderr)
            break

        f = out_dir / f"round-{n}.md"
        write_text_lf(f, f"<!-- model: {model} | round {n} | 未经核实，禁止直接发布 -->\n\n{draft}\n")

        predicted = _predict(topic, draft if n == 1 else previous + "\n\n" + draft)
        history.append({
            "round": n,
            "elapsed_s": resp.get("_elapsed_s"),
            "prompt_tokens": resp.get("prompt_eval_count"),
            "output_tokens": resp.get("eval_count"),
            "draft_chars": len(draft),
            "failing_after_merge": [r.rule_id for r in predicted.failed],
        })
        print(f"\n第 {n} 轮：{len(draft)} 字符，{resp.get('_elapsed_s')}s，"
              f"预测合并后 {len(predicted.passed)}/{len(predicted.results)} 通过")
        for r in predicted.failed:
            print(f"  [ ] {r.message}")
        previous = (previous + "\n\n" + draft).strip() if n > 1 else draft
        if predicted.ok:
            break

    write_text_lf(out_dir / "draft.md", f"<!-- 合并自 {len(history)} 轮，未核实 -->\n\n{previous}\n")
    report_path = out_dir / "report.json"
    write_text_lf(report_path, json.dumps({
        "topic": str(topic),
        "model": model,
        "discipline": report.discipline,
        "started_at": started.isoformat(timespec="seconds"),
        "rounds": history,
        "before": {"passed": len(report.passed), "total": len(report.results),
                   "failing": [r.rule_id for r in report.failed]},
        "predicted": {"passed": len(predicted.passed), "total": len(predicted.results),
                      "failing": [r.rule_id for r in predicted.failed]},
        "draft_path": str((out_dir / "draft.md").as_posix()),
        "honest_notes": [
            "结构 rubric 全绿 ≠ 事实正确：数字、DOI、结论仍要靠 dshpaper verify 的四道门与人工复核。",
            "草稿只追加在 agent/drafts/ 下，paper.md 未被修改。",
        ],
    }, ensure_ascii=False, indent=2) + "\n")

    print(f"\n草稿：{out_dir / 'draft.md'}")
    print(f"报告：{report_path}")
    print("合并前必须逐段核对「待核实」占位；不要直接把草稿贴进 paper.md。")
    return 0 if predicted.ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dshpaper agent", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("run", help="one repair loop against the local model")
    p.add_argument("--topic", required=True)
    p.add_argument("--model", default="qwen3:14b")
    p.add_argument("--rounds", type=int, default=2)
    p.add_argument("--host", default=DEFAULT_HOST)
    p.add_argument("--max-tokens", type=int, default=1200)
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--dry-run", action="store_true", help="print the prompt only")
    args = parser.parse_args(argv)
    return run(args.topic, model=args.model, rounds=args.rounds, host=args.host,
               max_tokens=args.max_tokens, dry_run=args.dry_run, timeout=args.timeout)


if __name__ == "__main__":
    sys.exit(main())
