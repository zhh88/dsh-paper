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
import math
import re
import sys
from pathlib import Path

from .contract import write_text_lf
from .distribute import take_home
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


def effort_of(manifest: dict, prose_lines: int, repro_lines: int, test_lines: int) -> dict:
    """Three kinds of cost, kept apart on purpose.

    `measured` is what a machine counted. `declared` is what the author says about
    their own hours — a *range*, because a point estimate would claim a precision
    nobody has. `compute` is token spend, which is real but tiny next to labor.

    Mixing them is exactly how `cost_usd = 0` happened: the field measured token
    spend, then reported that number as the cost of the article.
    """
    declared = manifest.get("effort") or {}
    measured = {
        "machine_seconds": round(float(manifest.get("duration_ms") or 0) / 1000, 2),
        "prose_lines": prose_lines,
        "repro_lines": repro_lines,
        "test_lines": test_lines,
    }
    measured["artifact_lines"] = prose_lines + repro_lines + test_lines

    low, high = declared.get("human_hours_low"), declared.get("human_hours_high")
    human = None
    if isinstance(low, (int, float)) and isinstance(high, (int, float)) and high >= low > 0:
        rate = declared.get("hourly_rate")
        human = {
            "hours_low": float(low),
            "hours_high": float(high),
            "hourly_rate": float(rate) if isinstance(rate, (int, float)) and rate > 0 else 0.0,
            "basis": str(declared.get("basis") or ""),
            "source": str(declared.get("source") or "self_reported"),
        }

    raw = declared.get("compute") or manuscript_compute(manifest) or {}
    tin, tout = raw.get("tokens_in"), raw.get("tokens_out")
    compute = None
    if isinstance(tin, (int, float)) and isinstance(tout, (int, float)) and (tin > 0 or tout > 0):
        compute = {
            "tokens_in": int(tin),
            "tokens_out": int(tout),
            "price_in_per_mtok": float(raw.get("price_in_per_mtok") or 0),
            "price_out_per_mtok": float(raw.get("price_out_per_mtok") or 0),
            "source": str(raw.get("source") or "estimated"),
            "basis": str(raw.get("basis") or ""),
        }
    return {"measured": measured, "declared": human, "compute": compute}


def manuscript_compute(manifest: dict) -> dict:
    """Accept the token block at top level too, for manifests written before 1.1."""
    return manifest.get("compute") or {}


def economics(row: dict, hourly_rate: float, platform: str, batch: int = 20) -> dict:
    """Hours and tokens become money only when a rate is known.

    There is no default wage baked in here, deliberately: the author's hour is
    worth whatever they could earn doing something else, and this module has no
    way to know that. A hard-coded $50/h would be the same class of bug as the
    hard-coded `1080p / 30 FPS` rubric — a constant that happens to fit one case
    and quietly lies about the rest.

    The rate comes from `--hourly-rate` first, then `effort.hourly_rate` in the
    manifest. Token cost needs no rate, so it is reported either way.
    """
    human = row["effort"]["declared"]
    compute = row["effort"].get("compute")
    pricing = row.get("pricing") or {}
    price = pricing.get(platform) if isinstance(pricing, dict) else pricing

    declared_rate = (human or {}).get("hourly_rate") or 0.0
    rate = hourly_rate if hourly_rate > 0 else float(declared_rate)

    out: dict = {"hourly_rate": rate, "platform": platform, "price": price}

    token_cost = 0.0
    if compute:
        token_cost = round(
            compute["tokens_in"] / 1_000_000 * compute["price_in_per_mtok"]
            + compute["tokens_out"] / 1_000_000 * compute["price_out_per_mtok"],
            2,
        )
        out["token_cost"] = token_cost
        out["tokens_in"] = compute["tokens_in"]
        out["tokens_out"] = compute["tokens_out"]
        out["token_source"] = compute["source"]

    if human is None and not compute:
        out["status"] = "EFFORT_NOT_DECLARED"
        return out
    if human is not None:
        out["hours"] = [human["hours_low"], human["hours_high"]]

    if rate <= 0:
        # No rate: report the token bill, refuse to invent a wage.
        out["status"] = "RATE_NOT_GIVEN" if not compute else "TOKEN_ONLY"
        if compute:
            out["cost_low"] = out["cost_high"] = token_cost
        return out

    if human is None:
        out["cost_low"] = out["cost_high"] = token_cost
        out["status"] = "TOKEN_ONLY"
    else:
        out["labor_low"] = round(human["hours_low"] * rate, 2)
        out["labor_high"] = round(human["hours_high"] * rate, 2)
        out["cost_low"] = round(out["labor_low"] + token_cost, 2)
        out["cost_high"] = round(out["labor_high"] + token_cost, 2)
        # Share of cost that is machine, not human. This is the number that says
        # whether "AI wrote it" is even the right story about the price.
        out["token_share"] = round(token_cost / out["cost_high"], 3) if out["cost_high"] else 0.0
        out["status"] = "OK"

    # The ladder is the useful part: it answers "how many sales at each price"
    # before anyone commits to a price. A price chosen first and justified later
    # is how products end up needing 200 sales to cover one article.
    out["ladder"] = {
        price_point: math.ceil(out["cost_high"] / take_home(price_point, platform, batch)["net"])
        for price_point in (9, 19, 49)
        if take_home(price_point, platform, batch)["net"] > 0
    }
    if not price:
        out["status"] = out["status"] if out["status"] != "OK" else "NO_PRICE"
        return out
    net = take_home(float(price), platform, batch)["net"]
    out["net_per_unit"] = net
    # Conservative on purpose: the expensive end of the estimate must still repay.
    out["units_to_break_even"] = math.ceil(out["cost_high"] / net) if net > 0 else None
    return out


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
    manifest: dict = {}
    manifest_path = topic_dir / "paper-manifest.json"
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            declared_score = manifest.get("score")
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

    effort = effort_of(
        manifest,
        prose_lines=len(body.splitlines()),
        repro_lines=len(repro_src.splitlines()),
        test_lines=len(test_src.splitlines()),
    )
    if manifest and effort["declared"] is None:
        findings.append(
            "EFFORT_NOT_DECLARED: manifest 里没有 effort 人时区间，"
            "单篇成本就无法折算 —— `cost_usd` 只记 token，不等于写这篇花了多少"
        )
    pricing = manifest.get("pricing") if manifest else None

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
        "effort": effort,
        "pricing": pricing,
        "findings": findings,
        "notes": notes,
        "ok": not findings,
    }


def summarize(rows: list[dict], econ: list[dict] | None = None) -> dict:
    """Cross-paper view. Identical scores across papers mean the score has no resolution."""
    scores = [r["declared_score"] for r in rows if r["declared_score"] is not None]
    ratios = [r["numbers"]["trace_ratio"] for r in rows if r["numbers"]["trace_ratio"] is not None]
    declared = [r["effort"]["declared"] for r in rows if (r.get("effort") or {}).get("declared")]
    out = {
        "papers": len(rows),
        "ok": sum(1 for r in rows if r["ok"]),
        "score_values": scores,
        "score_distinct": len({str(s) for s in scores}),
        "trace_ratio_avg": round(sum(ratios) / len(ratios), 3) if ratios else None,
        "papers_with_numbers": len(ratios),
        "papers_with_effort": len(declared),
        "hours_low": round(sum(d["hours_low"] for d in declared), 1) if declared else None,
        "hours_high": round(sum(d["hours_high"] for d in declared), 1) if declared else None,
    }
    if econ:
        costs = [e for e in econ if e.get("cost_high") is not None]
        out["cost_low"] = round(sum(e["cost_low"] for e in costs), 2) if costs else None
        out["cost_high"] = round(sum(e["cost_high"] for e in costs), 2) if costs else None
        token = [e for e in econ if e.get("token_cost")]
        out["token_cost"] = round(sum(e["token_cost"] for e in token), 2) if token else None
        priced = [e for e in econ if e.get("units_to_break_even") is not None]
        out["papers_priced"] = len(priced)
        out["units_to_break_even"] = (
            sum(e["units_to_break_even"] for e in priced) if priced else None
        )
    return out


def format_report(row: dict, econ: dict | None = None) -> str:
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
    ]
    lines.extend(_effort_lines(row["effort"], econ))
    lines.append("")
    if row["findings"]:
        lines.append("  未通过项：")
        lines.extend(f"    - {f}" for f in row["findings"])
    else:
        lines.append("  全部通过。")
    if row["notes"]:
        lines.append("  说明（不影响通过）：")
        lines.extend(f"    · {n}" for n in row["notes"])
    return "\n".join(lines)


def _effort_lines(effort: dict, econ: dict | None) -> list[str]:
    """Spell out what was measured, what was claimed, and what is still unknown."""
    m = effort["measured"]
    lines = [
        f"  机器投入   {m['machine_seconds']} 秒；正文 {m['prose_lines']} 行 + 复现代码 "
        f"{m['repro_lines']} 行 + 测试 {m['test_lines']} 行 = {m['artifact_lines']} 行"
    ]
    d = effort["declared"]
    if d is None:
        lines.append("  人力投入   未声明（manifest 缺 effort 字段）")
    else:
        rate_txt = f"，按 ${d['hourly_rate']:g}/h" if d["hourly_rate"] > 0 else ""
        basis = f"；依据：{d['basis']}" if d["basis"] else ""
        lines.append(
            f"  人力投入   自报 {d['hours_low']:g}–{d['hours_high']:g} 小时"
            f"{rate_txt}（{d['source']}）{basis}"
        )
    c = effort.get("compute")
    if c:
        lines.append(
            f"  算力投入   {c['tokens_in'] / 1e6:.2f}M in / {c['tokens_out'] / 1e6:.2f}M out "
            f"@ ${c['price_in_per_mtok']:g}/${c['price_out_per_mtok']:g} 每 Mtok"
            f"（{c['source']}）"
        )
    else:
        lines.append("  算力投入   未记录 token")
    if econ is None:
        return lines

    status = econ.get("status")
    if status == "RATE_NOT_GIVEN":
        lines.append("  折算成本   未给时薪（--hourly-rate 或 effort.hourly_rate），只报人时")
        return lines
    if econ.get("labor_high") is not None:
        lines.append(
            f"  折算成本   人力 ${econ['labor_low']:,.0f}–${econ['labor_high']:,.0f} + 算力 "
            f"${econ.get('token_cost', 0):,.2f} = ${econ['cost_low']:,.0f}–"
            f"${econ['cost_high']:,.0f}（${econ['hourly_rate']:g}/h）"
        )
        if econ.get("token_cost"):
            lines.append(
                f"  算力占比   {econ['token_share'] * 100:.1f}% —— 成本几乎全在人，不在 token"
            )
    elif econ.get("token_cost"):
        lines.append(
            f"  折算成本   仅算力 ${econ['token_cost']:,.2f}（人力未声明或未给时薪）"
        )

    if not econ.get("ladder"):
        return lines
    if status == "NO_PRICE":
        lines.append("  回本单量   manifest 未定价；" + _ladder_line(econ))
    elif econ.get("net_per_unit"):
        lines.append(
            f"  回本单量   定价 ${econ['price']:g}（{econ['platform']} 净 "
            f"${econ['net_per_unit']:.2f}/单）→ 需 {econ['units_to_break_even']} 单"
            f"（取成本上限，保守）"
        )
        lines.append("  价位敏感   " + _ladder_line(econ))
    return lines


def _ladder_line(econ: dict) -> str:
    ladder = econ.get("ladder") or {}
    if not ladder:
        return "n/a"
    return " / ".join(f"${p} → {n} 单" for p, n in sorted(ladder.items()))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dshpaper audit", description="numeric provenance audit")
    parser.add_argument("--topic", help="one topic directory, e.g. examples/sparse-to-complete")
    parser.add_argument("--all", action="store_true", help="every directory under examples/")
    parser.add_argument("--examples", default="examples", help="root for --all")
    parser.add_argument("--evidence", help="override the evidence snapshot directory")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--out", help="also write the JSON report here")
    parser.add_argument(
        "--hourly-rate",
        type=float,
        default=0.0,
        help="override the rate in manifest effort.hourly_rate; 0 = use the manifest, "
             "and if that is absent too, report hours without converting to money",
    )
    parser.add_argument("--platform", default="creem", choices=["creem", "gumroad"])
    parser.add_argument("--batch", type=int, default=20, help="units per payout, for fee amortization")
    args = parser.parse_args(argv)

    if not args.topic and not args.all:
        parser.error("need --topic DIR or --all")

    topics = (
        [Path(args.topic)]
        if args.topic
        else sorted(p for p in Path(args.examples).iterdir() if (p / "paper.md").exists())
    )
    rows = [audit(t, Path(args.evidence) if args.evidence else None) for t in topics]
    econ = [economics(r, args.hourly_rate, args.platform, args.batch) for r in rows]

    payload = {"rows": rows, "economics": econ, "summary": summarize(rows, econ)}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for row, e in zip(rows, econ):
            print(format_report(row, e))
        if len(rows) > 1:
            s = payload["summary"]
            print(f"汇总：{s['papers']} 篇，{s['ok']} 篇通过；"
                  f"平均可追溯率 {s['trace_ratio_avg']}；"
                  f"自评分取值 {s['score_values']}（不同值 {s['score_distinct']} 种）")
            if s["score_distinct"] <= 1 and len(s["score_values"]) > 1:
                print("  注意：多篇自评分完全相同 —— 该标量没有区分度，不能当质量指标用。")
            if s.get("hours_low") is not None:
                rate = next((e["hourly_rate"] for e in econ if e.get("hourly_rate")), 0.0)
                total = (
                    f"人力合计 {s['hours_low']:g}–{s['hours_high']:g} 小时"
                    f"（{s['papers_with_effort']} 篇已声明）"
                )
                if s.get("cost_high") is not None and rate:
                    total += (
                        f" + 算力 ${s.get('token_cost') or 0:,.2f}"
                        f" = ${s['cost_low']:,.0f}–${s['cost_high']:,.0f}（${rate:g}/h）"
                    )
                if s.get("units_to_break_even") is not None:
                    total += (
                        f"；已定价的 {s['papers_priced']} 篇合计需 "
                        f"{s['units_to_break_even']} 单回本"
                    )
                print(total)

    if args.out:
        write_text_lf(Path(args.out), json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return 0 if payload["summary"]["ok"] == len(rows) else 3


if __name__ == "__main__":
    sys.exit(main())
