"""Gate 0: evidence that anybody wants the thing before we build and sell it.

The other gates answer "is this accurate?". This one answers "did anyone ask
for it?". It deliberately does **not** plug into `check`: a paper can be
structurally sound and still have no buyers, and making `check` fail on that
would create a permanently red acceptance test — the gaussian-splatting lesson.

Signals are tiered by how close they are to money:

    attention  somebody noticed (stars, forks, views, media coverage)
    pain       somebody is blocked (an issue asking how to reproduce)
    purchase   somebody said they would pay, or actually paid

A topic is `verified` for selling with one purchase signal, or two independent
pain signals. `status` is computed here from the signals — never read from the
manifest, so writing `status: verified` by hand cannot bypass the gate.

`--funnel` adds the marketing view without weakening the money gate: a personal
blog / media write-up is a top-of-funnel `attention` signal, not a purchase.
This is the honest version of "there is demand, we just have to dig": coverage
and stars are evidence that a topic is worth writing about, never evidence that
anybody will pay $29 for our write-up. The gate still requires pain or money.

The absence of signal is a fact, not an error. Topics without signal are still
fine as free material; they just cannot be put in a paid bundle.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

TIERS = ("attention", "pain", "purchase")
TIER_ORDER = {name: i for i, name in enumerate(TIERS)}

#: Where the signal came from. `blog` means a page we published ourselves;
#: everything else is third-party. Used by `--funnel` only, never by the gate.
CHANNELS = ("github", "media", "venue", "blog", "forum", "direct", "other")

#: A signal must carry all of these or it cannot be counted. In particular an
#: unsourced claim ("people are interested") is not evidence.
REQUIRED = ("kind", "tier", "url", "observed", "observed_at")


def normalize_signals(manifest: dict) -> tuple[list[dict], list[str]]:
    """Return (usable signals, malformed-signal notes)."""
    raw = (manifest.get("demand") or {}).get("signals") or []
    if not isinstance(raw, list):
        return [], ["demand.signals 必须是数组"]

    clean: list[dict] = []
    problems: list[str] = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            problems.append(f"signal[{i}] 不是对象")
            continue
        missing = [k for k in REQUIRED if not str(item.get(k) or "").strip()]
        if missing:
            problems.append(f"signal[{i}] 缺字段：{', '.join(missing)}")
            continue
        tier = str(item["tier"]).strip().lower()
        if tier not in TIER_ORDER:
            problems.append(f"signal[{i}] tier 非法：{tier}（应为 {'/'.join(TIERS)}）")
            continue
        channel = str(item.get("channel") or "other").strip().lower() or "other"
        if channel not in CHANNELS:
            problems.append(f"signal[{i}] channel 非法：{channel}（应为 {'/'.join(CHANNELS)}）")
            channel = "other"

        # `reach` is optional and never promotes a signal. A wrong type is
        # dropped with a note rather than silently read as zero.
        reach_raw = item.get("reach")
        reach: int | None = None
        if reach_raw is not None and str(reach_raw).strip():
            try:
                reach = int(reach_raw)
                if reach < 0:
                    raise ValueError("negative")
            except (TypeError, ValueError):
                problems.append(f"signal[{i}] reach 不是非负整数：{reach_raw!r}（已忽略）")

        clean.append({
            "kind": str(item["kind"]).strip(),
            "tier": tier,
            "channel": channel,
            "reach": reach,
            "url": str(item["url"]).strip(),
            "observed": str(item["observed"]).strip(),
            "observed_at": str(item["observed_at"]).strip(),
        })
    return clean, problems


def funnel_of(signals: list[dict], counts: dict, buyers: int) -> dict:
    """Marketing view of the same evidence.

    `content_published` counts only pages we published (`channel=blog`), so an
    unshipped draft can never be mistaken for traffic. `external_reach` is the
    sum of explicitly measured numbers (stars, views) — a lower bound, since
    most signals have no number at all.
    """
    per_channel = {c: sum(1 for s in signals if s["channel"] == c) for c in CHANNELS}
    external_reach = sum(s["reach"] for s in signals if s["reach"] is not None)

    if buyers >= 1 or counts["purchase"] >= 1:
        next_step = "已有成交：复盘获客渠道，放大同类选题"
    elif counts["pain"] >= 2:
        next_step = "主题痛点成立；去 issue/评论区收集 1 条具名愿付信号"
    elif counts["pain"] == 1:
        next_step = "单点痛点还不够；再找一条独立复现障碍或具名愿付信号"
    elif counts["attention"] >= 1 and per_channel["blog"] == counts["attention"]:
        next_step = "已发免费文章；未接阅读统计，先补测量再谈转化"
    elif counts["attention"] >= 1:
        next_step = "有关注无痛点：发免费拆解，测阅读与评论再决定投产"
    else:
        next_step = "零信号：只做免费内容，不进付费包"

    return {
        "content_published": per_channel["blog"],
        "external_reach": external_reach,
        "per_channel": per_channel,
        "pain": counts["pain"],
        "purchase": counts["purchase"],
        "buyers_confirmed": buyers,
        "next_step": next_step,
        # A reminder that travels with the numbers into --json consumers.
        "caveat": "内容/关注/痛点都不是购买意愿；只有具名愿付或成交才能确认定价。",
    }


def evaluate(topic: str | Path) -> dict:
    """Compute demand status for one topic. Missing manifest is a valid result."""
    t = Path(topic)
    if not t.is_absolute():
        t = (Path.cwd() / t).resolve()
    manifest_path = t / "paper-manifest.json"
    if not manifest_path.is_file():
        return {
            "topic": str(t),
            "slug": t.name,
            "status": "NO_MANIFEST",
            "signals": [],
            "counts": {k: 0 for k in TIERS},
            "buyers_confirmed": 0,
            "funnel": funnel_of([], {k: 0 for k in TIERS}, 0),
            "problems": [f"{t.name}: 没有 paper-manifest.json，无从记录需求证据"],
            "note": "演示/占位样例，不进入商品线",
        }

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    demand = manifest.get("demand") or {}
    signals, problems = normalize_signals(manifest)
    counts = {tier: sum(1 for s in signals if s["tier"] == tier) for tier in TIERS}
    buyers = int(demand.get("buyers_confirmed") or 0) or counts["purchase"]

    if counts["purchase"] >= 1 or buyers >= 1:
        status = "VERIFIED"
    elif counts["pain"] >= 2:
        status = "VERIFIED"
    else:
        status = "UNVERIFIED"

    return {
        "topic": str(t),
        "slug": manifest.get("slug") or t.name,
        "status": status,
        "signals": signals,
        "counts": counts,
        "buyers_confirmed": buyers,
        "funnel": funnel_of(signals, counts, buyers),
        "problems": problems,
        "note": demand.get("note") or "",
        "checked_at": demand.get("checked_at") or "",
    }


def gate_reasons(report: dict) -> list[str]:
    """Why this topic may not enter a paid bundle. Empty list means it may."""
    slug = report.get("slug", "?")
    reasons: list[str] = []
    if report["status"] == "NO_MANIFEST":
        return [f"{slug}: 无 manifest，需求证据无法记录"]
    reasons.extend(report.get("problems", []))
    if report["status"] != "VERIFIED":
        counts = report["counts"]
        reasons.append(
            f"{slug}: 需求未验证（购买信号 {counts['purchase']}、痛点信号 {counts['pain']}、"
            f"关注信号 {counts['attention']}）；需要 1 条购买信号或 2 条独立痛点信号"
        )
    return reasons


def warnings_of(report: dict) -> list[str]:
    """Non-blocking caveats. They travel with the report but never gate it."""
    out: list[str] = []
    if report.get("status") == "VERIFIED" and report["counts"]["purchase"] == 0:
        out.append(
            f"{report['slug']}: 靠痛点信号验证，只证明主题有障碍；"
            f"具名愿付 {report['buyers_confirmed']}，定价仍未验证"
        )
    return out


def format_row(report: dict) -> str:
    c = report["counts"]
    tag = f"购{c['purchase']}/痛{c['pain']}/关{c['attention']}"
    return f"{report['slug']:<28} {report['status']:<12} {tag:<12} {report['note'][:48]}"


def format_funnel_row(report: dict) -> str:
    f = report["funnel"]
    return (
        f"{report['slug']:<28} 内容{f['content_published']:<3} "
        f"触达{f['external_reach']:<6} 痛{f['pain']:<2} 购{f['purchase']:<2} "
        f"{f['next_step']}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dshpaper demand",
        description="gate 0: is there evidence that anyone wants this paper write-up?",
    )
    parser.add_argument("--topic", help="one topic directory")
    parser.add_argument("--all", action="store_true", help="scan examples/*")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument(
        "--funnel", action="store_true",
        help="show content → reach → pain → purchase (does not change the gate)",
    )
    args = parser.parse_args(argv)

    if not args.topic and not args.all:
        parser.error("give --topic DIR or --all")

    if args.topic:
        reports = [evaluate(args.topic)]
    else:
        root = Path("examples")
        if not root.is_dir():
            parser.error("examples/ not found; run from the repository root")
        reports = [evaluate(p) for p in sorted(root.iterdir()) if p.is_dir()]

    if args.json:
        print(json.dumps(reports, ensure_ascii=False, indent=2))
    else:
        if args.funnel:
            print("slug                         内容  触达   痛  购  下一步")
            for r in reports:
                print(format_funnel_row(r))
            print("\n注：内容=本站已发布文章数；触达=可量化的外部信号（star/浏览）之和，是下界。")
            print("    关注/痛点都不是购买意愿；只有具名愿付或成交才能确认定价。")
        else:
            for r in reports:
                print(format_row(r))
                for p in r["problems"]:
                    print(f"  ! {p}")
            verified = sum(1 for r in reports if r["status"] == "VERIFIED")
            print(f"\n可售 {verified}/{len(reports)}；UNVERIFIED 只能做免费内容，不得进付费包。")
        for r in reports:
            for w in warnings_of(r):
                print(f"  ~ {w}")

    # A report is not a pass/fail gate: NO_MANIFEST and UNVERIFIED are facts.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
