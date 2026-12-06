#!/usr/bin/env python3
"""Measure what the four gates deliberately do not: numeric provenance.

    dshpaper audit --topic examples/sparse-to-complete
    dshpaper audit --all --json

Why this exists
---------------
`gate_1_fact_provenance` proves a URL was fetched and its bytes did not change.
That is a claim about *reachability*, not about *truth*. An article can pass all
four gates while every metric number in it is copy-pasted from a PDF that was
never stored — the gates never look at the numbers.

This module does look. It extracts high-precision literals (>= 2 decimals, i.e.
the shapes that look like measured results rather than "4 张照片") and answers
one question per literal: does this string exist anywhere in the evidence
snapshots we actually kept?

The honest answer is often zero, and that is the point: an audit that can only
return "pass" is worthless. `metric_literals` in the frontmatter is reported
separately and deliberately **not** counted as provenance — self-declaration is
not a source.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from .contract import write_text_lf
from . import pdftext

#: shapes that indicate a measured value, not a count of photos
PRECISE_NUMBER = re.compile(r"(?<![\d.])\d+\.\d{2,}")

#: markers that mean "nobody has filled this in yet"
PLACEHOLDER = re.compile(r"【待(?:填|核实|补)|TODO|TBD|占位")

#: a snapshot whose media type is a PDF or whose host serves full text
CONTENT_MEDIA = ("application/pdf", "text/plain")


def read_frontmatter(paper: Path) -> dict:
    """Parse the leading `---` block without a YAML dependency.

    Only flat `key: value` and `key: [..]` pairs are understood — the same subset
    the rubric reads, kept in sync on purpose.
    """
    text = paper.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    meta: dict[str, object] = {}
    for line in text[3:end].splitlines():
        if not line.strip() or line.lstrip().startswith("#") or ":" not in line:
            continue
        key, _, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            meta[key] = [v.strip().strip("\"'") for v in inner.split(",") if v.strip()]
        else:
            meta[key] = value.strip("\"'")
    return meta


def body_of(text: str) -> str:
    """Everything after the frontmatter — declarations must not vouch for prose."""
    if not text.startswith("---"):
        return text
    end = text.find("\n---", 3)
    return text[end + 4 :] if end >= 0 else text


def snapshot_blob(evidence_dir: Path) -> tuple[str, list[dict]]:
    """Concatenate every kept snapshot, inflating PDFs into searchable text."""
    items: list[dict] = []
    chunks: list[str] = []
    for path in sorted(evidence_dir.glob("*.bin")) if evidence_dir.is_dir() else []:
        raw = path.read_bytes()
        if raw[:5] == b"%PDF-":
            text = pdftext.extract_text(raw)
            readable = pdftext.looks_textual(text)
            items.append(
                {
                    "file": path.name,
                    "bytes": len(raw),
                    "kind": "pdf",
                    "textual": readable,
                    "text_chars": len(text),
                }
            )
            if readable:
                chunks.append(text)
            continue
        text = raw.decode("utf-8", "ignore")
        items.append(
            {
                "file": path.name,
                "bytes": len(raw),
                "kind": "text",
                "textual": bool(text.strip()),
                "text_chars": len(text),
            }
        )
        chunks.append(text)
    return "\n".join(chunks), items


def numbers_in(text: str) -> set[str]:
    """Three-decimal values the source actually typed, keyed as strings.

    No boundary assertions on purpose: table cells typeset flush against each
    other (`18.5220.6530.668`), and left-to-right non-overlapping matching is what
    recovers all three values from a run like that.
    """
    return {f"{float(m):.3f}" for m in re.findall(r"\d{1,3}\.\d{3}", text)}


def find_derivation(source_numbers: set[str], value: str) -> str | None:
    """Explain a value that never appears verbatim: `20.360 − 18.522 = 1.838`.

    Ablation tables usually publish the ablated PSNR, not the delta the writer
    quotes. A subtraction that reproduces the number exactly is strong evidence
    the value was computed rather than invented — and it hands the reader the
    formula to check. Returns None when no pair explains it, which is the case
    worth being suspicious about.
    """
    try:
        target = round(float(value), 3)
    except ValueError:
        return None
    key = f"{target:.3f}"
    for candidate in source_numbers:
        base = float(candidate)
        other = round(base - target, 3)
        if other <= 0:
            continue
        if f"{other:.3f}" in source_numbers:
            return f"{base:.3f} − {other:.3f} = {key}"
    return None


def table_rows(body: str) -> list[tuple[str, list[str]]]:
    """Numeric table rows from the Markdown body: (first cell, numbers in order)."""
    rows: list[tuple[str, list[str]]] = []
    for line in body.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|") or stripped.count("|") < 4:
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        numbers: list[str] = []
        for cell in cells[1:]:
            numbers.extend(PRECISE_NUMBER.findall(cell))
        if len(numbers) >= 3:
            rows.append((cells[0].strip("* ") or "?", numbers))
    return rows


def sequence_verified(body: str, corpus: str) -> list[tuple[str, list[str]]]:
    """Rows whose values appear in the source as one unbroken run, in the same order.

    A table typeset as `MeshAnything0.3270.1280.2640.110` proves more than "these
    digits exist somewhere": it proves the order. If the article's row reproduces
    that run, the column mapping is not a guess. This is the only cheap way to
    check a transcription without a PDF layout engine.
    """
    verified: list[tuple[str, list[str]]] = []
    for label, numbers in table_rows(body):
        if "".join(numbers) in corpus:
            verified.append((label, numbers))
    return verified


def _formula_in_body(body: str, formula: str) -> bool:
    """A derivation is only checkable by the reader if the subtraction is printed."""
    operands = formula.split(" = ")[0]
    return operands in body


def audit(topic_dir: Path, evidence_dir: Path | None = None) -> dict:
    """Return a fact vector for one topic. No scores, no weights, no 0-10."""
    topic_dir = Path(topic_dir)
    paper = topic_dir / "paper.md"
    text = paper.read_text(encoding="utf-8")
    body = body_of(text)
    meta = read_frontmatter(paper)

    if evidence_dir is None:
        uid = meta.get("paper_uid") or topic_dir.name
        evidence_dir = Path("agent/state/evidence") / str(uid)

    blob, snapshots = snapshot_blob(Path(evidence_dir))

    precise = sorted(set(PRECISE_NUMBER.findall(body)))
    kinds = {n: pdftext.match_kind(blob, n) for n in precise}
    source_numbers = numbers_in(pdftext.literal_text(blob)) if blob else set()
    derivations: dict[str, str] = {}
    for number in precise:
        if kinds[number] != "absent":
            continue
        formula = find_derivation(source_numbers, number)
        if formula:
            kinds[number] = "derived"
            derivations[number] = formula
    exact = [n for n in precise if kinds[n] == "exact"]
    embedded = [n for n in precise if kinds[n] == "embedded"]
    derived = [n for n in precise if kinds[n] == "derived"]
    untraceable = [n for n in precise if kinds[n] == "absent"]
    literal_corpus = pdftext.literal_text(blob) if blob else ""
    verified_rows = sequence_verified(body, literal_corpus)
    covered = {n for _label, numbers in verified_rows for n in numbers}
    embedded_unverified = [n for n in embedded if n not in covered]
    declared = meta.get("metric_literals") or []
    if isinstance(declared, str):
        declared = [declared]
    declared_but_unstored = [n for n in declared if pdftext.match_kind(blob, str(n)) == "absent"]

    placeholders = len(PLACEHOLDER.findall(body))
    content_snapshots = [s for s in snapshots if s["kind"] == "pdf"]
    readable_snapshots = [s for s in snapshots if s["textual"]]

    tests_dir = topic_dir / "tests"
    test_src = "".join(p.read_text(encoding="utf-8") for p in sorted(tests_dir.glob("*.py"))) if tests_dir.is_dir() else ""
    repro = topic_dir / "repro_minimal.py"
    repro_src = repro.read_text(encoding="utf-8") if repro.exists() else ""

    declared_score = None
    manifest_path = topic_dir / "paper-manifest.json"
    if manifest_path.exists():
        try:
            declared_score = json.loads(manifest_path.read_text(encoding="utf-8")).get("score")
        except json.JSONDecodeError:
            declared_score = None

    findings: list[str] = []
    notes: list[str] = []
    if untraceable and not content_snapshots:
        findings.append(
            f"NUMBERS_UNTRACEABLE: {len(untraceable)}/{len(precise)} 个指标数字不在任何证据快照里，"
            "且没有任何全文快照（PDF）——核验链停在元数据层"
        )
    elif content_snapshots and not readable_snapshots:
        findings.append(
            "FULLTEXT_UNREADABLE: 有全文快照但解不出可读文本（CID 字体），"
            "不能声称数字已核验"
        )
    elif untraceable:
        findings.append(
            f"NUMBERS_PARTIAL: {len(untraceable)}/{len(precise)} 个指标数字在快照中找不到："
            + "、".join(untraceable[:5])
        )
    if embedded:
        if verified_rows and not embedded_unverified:
            total = sum(len(numbers) for _label, numbers in verified_rows)
            notes.append(
                f"NUMBERS_SEQUENCE_VERIFIED: {len(verified_rows)} 行表格 / {total} 个数字，"
                "与原文排版序列逐位一致（列归属已被顺序背书），"
                f"如 {verified_rows[0][0]}"
            )
        else:
            backed = sum(1 for n in embedded if n in covered)
            if verified_rows:
                notes.append(
                    f"NUMBERS_EMBEDDED: 黏连 {len(embedded)} 个，其中 {backed} 个由 "
                    f"{len(verified_rows)} 行表格顺序背书，剩 {len(embedded_unverified)} 个在正文叙述里"
                    "（无整行可对），列归属建议人工扫一眼"
                )
            else:
                notes.append(
                    f"NUMBERS_EMBEDDED: 黏连 {len(embedded)} 个，正文没有可对齐的整行表格，"
                    "列归属建议人工扫一眼"
                )
    unannotated = {
        k: v for k, v in derivations.items() if not _formula_in_body(body, v)
    }
    if derived and not unannotated:
        notes.append(
            f"NUMBERS_DERIVED: {len(derived)} 个数字是派生量，算式已写在正文"
            f"（{'; '.join(sorted(derivations.values())[:2])}）"
        )
    elif unannotated:
        findings.append(
            f"NUMBERS_DERIVED_UNANNOTATED: {len(unannotated)} 个派生数字没有写出算式，"
            "读者无法复核：" + "; ".join(f"{k} ← {v}" for k, v in sorted(unannotated.items())[:3])
        )
    if declared_but_unstored:
        if not manifest_path.exists():
            findings.append(
                f"NOT_IN_PIPELINE: 没有 paper-manifest.json，从未进入证据链；"
                f"却声明了 {len(declared_but_unstored)} 个指标值（"
                + "、".join(str(x) for x in declared_but_unstored[:3]) + "）无任何快照可对"
            )
        else:
            findings.append(
                f"DECLARED_WITHOUT_SOURCE: metric_literals 里 {len(declared_but_unstored)} 个值在快照中找不到："
                + "、".join(str(x) for x in declared_but_unstored[:5])
            )
    if placeholders:
        findings.append(f"PLACEHOLDER: 正文残留 {placeholders} 处待填标记")
    if not test_src.count("assert"):
        findings.append("NO_ASSERTION: 测试里没有 assert，等于没有断言")
    if not repro_src:
        findings.append("NO_REPRO: 缺少 repro_minimal.py")

    return {
        "topic": topic_dir.as_posix(),
        "paper_uid": meta.get("paper_uid") or "",
        "discipline": meta.get("discipline") or "",
        "evidence": {
            "snapshots": len(snapshots),
            "content_snapshots": len(content_snapshots),
            "readable_snapshots": len(readable_snapshots),
            "bytes": sum(s["bytes"] for s in snapshots),
            "items": snapshots,
        },
        "numbers": {
            "precise_total": len(precise),
            "exact": len(exact),
            "embedded": len(embedded),
            "embedded_unverified": len(embedded_unverified),
            "verified_rows": [{"row": label, "values": len(numbers)}
                              for label, numbers in verified_rows],
            "derived": len(derived),
            "derivations": derivations,
            "traceable": len(exact) + len(embedded) + len(derived),
            "trace_ratio": (
                round((len(exact) + len(embedded) + len(derived)) / len(precise), 3)
                if precise
                else None
            ),
            "untraceable_sample": untraceable[:8],
            "declared_in_frontmatter": len(declared),
            "declared_without_source": len(declared_but_unstored),
        },
        "prose": {"placeholders": placeholders, "body_chars": len(body)},
        "repro": {
            "lines": len(repro_src.splitlines()),
            "tests": test_src.count("def test_"),
            "asserts": test_src.count("assert"),
        },
        "declared_score": declared_score,
        "findings": findings,
        "notes": notes,
        "ok": not findings,
    }


def summarize(rows: list[dict]) -> dict:
    """Cross-paper view. Identical scores across papers mean the score has no resolution."""
    scores = [r["declared_score"] for r in rows if r["declared_score"] is not None]
    ratios = [r["numbers"]["trace_ratio"] for r in rows if r["numbers"]["trace_ratio"] is not None]
    return {
        "papers": len(rows),
        "ok": sum(1 for r in rows if r["ok"]),
        "score_values": scores,
        "score_distinct": len({str(s) for s in scores}),
        "trace_ratio_avg": round(sum(ratios) / len(ratios), 3) if ratios else None,
        "papers_with_numbers": len(ratios),
    }


def format_report(row: dict) -> str:
    n, e = row["numbers"], row["evidence"]
    ratio = "n/a" if n["trace_ratio"] is None else f"{n['trace_ratio'] * 100:.0f}%"
    lines = [
        f"审计：{row['topic']}",
        f"  证据快照   {e['snapshots']} 份 / {e['bytes']} 字节，"
        f"全文 {e['content_snapshots']} 份（可读 {e['readable_snapshots']} 份）",
        f"  指标数字   {n['precise_total']} 个，可查 {n['traceable']} 个（{ratio}）"
        f"：精确 {n['exact']} / 黏连 {n['embedded']} / 派生 {n['derived']} / 缺失 "
        f"{n['precise_total'] - n['traceable']}",
        f"  自报声明   metric_literals {n['declared_in_frontmatter']} 个，"
        f"其中 {n['declared_without_source']} 个在快照中找不到",
        f"  复现断言   {row['repro']['lines']} 行实现 / {row['repro']['tests']} 个测试 / "
        f"{row['repro']['asserts']} 处断言",
        "",
    ]
    if row["findings"]:
        lines.append("  未通过项：")
        lines.extend(f"    - {f}" for f in row["findings"])
    else:
        lines.append("  全部通过。")
    if row["notes"]:
        lines.append("  说明（不影响通过）：")
        lines.extend(f"    · {n}" for n in row["notes"])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dshpaper audit", description="numeric provenance audit")
    parser.add_argument("--topic", help="one topic directory, e.g. examples/sparse-to-complete")
    parser.add_argument("--all", action="store_true", help="every directory under examples/")
    parser.add_argument("--examples", default="examples", help="root for --all")
    parser.add_argument("--evidence", help="override the evidence snapshot directory")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--out", help="also write the JSON report here")
    args = parser.parse_args(argv)

    if not args.topic and not args.all:
        parser.error("need --topic DIR or --all")

    topics = (
        [Path(args.topic)]
        if args.topic
        else sorted(p for p in Path(args.examples).iterdir() if (p / "paper.md").exists())
    )
    rows = [audit(t, Path(args.evidence) if args.evidence else None) for t in topics]

    payload = {"rows": rows, "summary": summarize(rows)}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for row in rows:
            print(format_report(row))
        if len(rows) > 1:
            s = payload["summary"]
            print(f"汇总：{s['papers']} 篇，{s['ok']} 篇通过；"
                  f"平均可追溯率 {s['trace_ratio_avg']}；"
                  f"自评分取值 {s['score_values']}（不同值 {s['score_distinct']} 种）")
            if s["score_distinct"] <= 1 and len(s["score_values"]) > 1:
                print("  注意：多篇自评分完全相同 —— 该标量没有区分度，不能当质量指标用。")

    if args.out:
        write_text_lf(Path(args.out), json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return 0 if payload["summary"]["ok"] == len(rows) else 3


if __name__ == "__main__":
    sys.exit(main())
