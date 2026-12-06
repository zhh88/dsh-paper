#!/usr/bin/env python3
"""Turn one verified paper into a ready-to-paste product listing.

    dshpaper distribute --manifest examples/nexus-mesh-diffusion/paper-manifest.json \\
        --platform creem --price 12

Writes `listing/listing.md` + `listing.json` and prints the real take-home math
for that platform. The fee table is data, with the date it was checked, because
platform rates change and stale numbers are worse than none.

What this does NOT do: create the account, pass KYC, or upload the file. Those
are gated on identity documents and are deliberately left to a human.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .contract import write_text_lf

#: platform facts, verified 2026-12. Re-check before publishing a price.
#:
#: `rate`/`fixed` are the platform's own cut; `processor_*` is the card or PayPal
#: rail underneath it. Keeping them apart matters: Gumroad's "10% + 50¢" is not
#: the whole cost, the payment rail adds 2.9% + 30¢ on top — quoting only the
#: first number understates the fee by ~$1.14 on a $29 sale. Creem's 3.9% already
#: includes processing, hence zeros.
PLATFORMS = {
    "creem": {
        "name": "Creem",
        "model": "Merchant of Record（代收全球销售税）",
        "rate": 0.039,
        "fixed": 0.40,
        "processor_rate": 0.0,
        "processor_fixed": 0.0,
        "currency": "USD",
        "fee_note": "3.9% + $0.40 / 笔（已含支付通道）",
        "payout_cn": "支付宝（单笔 ≤ 5 万元人民币，个人年度 30–60 万元上限）；企业走本地银行无此上限",
        "payout_fee": "银行 $7 或 1%（取高）；USDC 2%；支付宝按官方文档",
        "payout_day": "每月 1 日 / 15 日",
        "support_cn": "中国大陆在 143 个商户支持国家/地区内（个人需支付宝 KYC）",
        "source": "docs.creem.io/merchant-of-record/supported-countries · finance/payout-accounts（2026-12 核对）",
    },
    "gumroad": {
        "name": "Gumroad",
        "model": "Marketplace + MoR",
        "rate": 0.10,
        "fixed": 0.50,
        "processor_rate": 0.029,
        "processor_fixed": 0.30,
        "payout_rate": 0.02,
        "currency": "USD",
        "fee_note": "自有链接 10% + $0.50，**外加**支付通道 2.9% + $0.30；Discover 成交统一 30%（含通道费）",
        "payout_cn": "中国大陆无本地银行打款，只能 PayPal（USD，1–3 工作日，另收 2%）",
        "payout_fee": "PayPal 提现 2%；PayPal Connect（买家侧结账选项）不是提现通道，需累计 $100 + 已成功提现一次",
        "payout_day": "每周五；起付门槛以卖家后台 Payments 页那行字为准（中国区历史上 $10 与 $100 两种说法并存）",
        "support_cn": "可注册；Gmail 邮箱可用；证件用身份证或护照 + 地址证明；不支持 Payoneer / Wise / 电汇",
        "source": "gumroad.com/help/article/13-getting-paid · /223-payoneer-and-gumroad（2026-12 核对）",
        "risks": "退款不退平台费与通道费；争议率 >1% 触发强制退款政策、>3% 暂停打款；切换提现国家会没收该国专属未付余额",
    },
}

NON_COMMERCIAL = {"CC-BY-NC-4.0", "CC-BY-NC-SA-4.0", "LicenseRef-Inria-NonCommercial"}


def take_home(price: float, platform: str, batch: int = 20) -> dict:
    """Per-unit economics. Payout cost is amortized over `batch` units per payout.

    Creem charges a flat $7-or-1% per payout, so quoting it per single sale would
    be nonsense (a $12 sale would look like it loses 58%). Gumroad's PayPal fee
    is proportional and needs no amortization.

    Both the platform cut and the payment rail are subtracted before the payout
    fee, because Gumroad takes its 2% off what actually landed in the balance.
    """
    p = PLATFORMS[platform]
    platform_fee = round(price * p["rate"] + p["fixed"], 2)
    processor_fee = round(
        price * p.get("processor_rate", 0.0) + p.get("processor_fixed", 0.0), 2
    )
    fees_total = round(platform_fee + processor_fee, 2)
    after_fees = round(price - fees_total, 2)
    payout_rate = p.get("payout_rate")
    if payout_rate:
        per_unit = round(after_fees * payout_rate, 2)
    else:
        batch_total = after_fees * max(batch, 1)
        per_unit = round(max(7.0, batch_total * 0.01) / max(batch, 1), 2)
    return {
        "price": price,
        "batch": batch,
        "platform_fee": platform_fee,
        "processor_fee": processor_fee,
        "fees_total": fees_total,
        "after_fees": after_fees,
        "payout_fee_estimate": per_unit,
        "net": round(after_fees - per_unit, 2),
        "net_ratio": round((after_fees - per_unit) / price, 3),
    }


def _first_para(paper: str) -> str:
    for block in paper.split("\n\n"):
        t = block.strip()
        if not t or t.startswith(("---", "#", ">", "|", "-")) or ":" in t[:20]:
            continue
        if len(t) > 40:
            return t.replace("\n", " ")
    return ""


def build_listing(manifest: dict, platform: str, price: float, topic: Path,
                  batch: int = 20) -> tuple[str, dict]:
    p = PLATFORMS[platform]
    title = str(manifest.get("title") or manifest.get("slug") or "untitled")
    slug = str(manifest.get("slug") or topic.name)
    uid = str(manifest.get("paper_uid") or "")
    paper = (topic / "paper.md").read_text(encoding="utf-8", errors="ignore") if (topic / "paper.md").is_file() else ""
    hook = _first_para(paper)
    math = take_home(price, platform, batch)

    listing = {
        "platform": platform,
        "name": f"{title}｜从论文到可跑的复现代码",
        "url_slug": slug,
        "price": price,
        "currency": p["currency"],
        "price_cents": int(round(price * 100)),
        "tags": ["computational-geometry", "mesh-generation", "paper-explained", "python", "reproduction"],
        "description_short": hook[:160],
        "paper_uid": uid,
        "license_spdx": manifest.get("license_spdx"),
        "take_home": math,
        "checked_at": date.today().isoformat(),
    }

    md = f"""# {p['name']} 上架物料 — {title}

- `paper_uid`：`{uid or '（未生成，先跑 dshpaper flywheel uid）'}`
- 定价：{p['currency']} {price:.2f}
- 许可证：`{manifest.get('license_spdx') or 'NOASSERTION'}`
- 平台：{p['name']}（{p['model']}）

## 1. 标题（≤ 60 字符）

{listing['name']}

## 2. 一句话钩子

{hook or '【待填：从 paper.md 第一段提炼一句钩子】'}

## 3. 详情页正文

> 这份物料卖的是**已经过门禁的复现包**：长文、零依赖代码、双跑一致的图、以及能复算的证据哈希。
> 不是论文翻译，也不是"AI 生成的解读"。

你将得到：

- 4 段结构长文（30 秒看懂 / 原理图解 / 代码复现 / 工程落地），每个数字都标了出处
- 零第三方依赖的 `repro_minimal.py`，`python repro_minimal.py` 直接跑
- 自绘 SVG 图解（矢量，可缩放），引用需注明来源
- `paper-manifest.json`：`paper_uid` + 证据 SHA-256 + 四道门禁报告

不包含：

- 论文作者的训练权重或官方代码（本包不是模型复刻）
- 任何"保证 SOTA"的承诺；指标都带前提条件与硬件声明

## 4. 定价与到手金额（{p['currency']}）

| 项目 | 金额 |
|---|---|
| 买家支付 | {math['price']:.2f} |
| 平台费（{p['fee_note']}） | -{math['platform_fee']:.2f} |
| 支付通道费 | -{math['processor_fee']:.2f} |
| 提现费（{batch} 件一次提现时摊到每件） | -{math['payout_fee_estimate']:.2f} |
| **到手** | **{math['net']:.2f}**（{math['net_ratio']*100:.1f}%） |

## 5. 退款与许可

- 7 天无理由退款（数字商品，平台政策为准）
- 个人学习与研究可用；不得转售、不得二次分发源文件
- 论文原文版权归原作者；本包只包含自绘素材与自写代码

## 6. 上架前必须人工确认

- [ ] 实名 / KYC 已通过（{p['support_cn']}）
- [ ] 提现路径已验证：{p['payout_cn']}
- [ ] 提现费与账期：{p['payout_fee']}；{p['payout_day']}
- [ ] 费率事实复核日期：{p['source']}
- [ ] 许可证允许商业分发（NC 许可只能免费发放）
"""
    return md, listing


def run(manifest_path: str, platform: str, price: float, out: str, *,
        force: bool = False, batch: int = 20) -> int:
    if platform not in PLATFORMS:
        print(f"未知平台：{platform}（可选：{', '.join(PLATFORMS)}）", file=sys.stderr)
        return 2
    if price <= 0:
        print("价格必须为正数", file=sys.stderr)
        return 2

    mp = Path(manifest_path)
    manifest = json.loads(mp.read_text(encoding="utf-8"))
    topic = Path(str(manifest.get("paper_dir") or mp.parent))
    if not topic.is_absolute():
        topic = (Path.cwd() / topic)
    if not (topic / "paper.md").is_file():
        topic = mp.parent

    spdx = str(manifest.get("license_spdx") or "")
    if spdx in NON_COMMERCIAL and not force:
        print(f"许可证 {spdx} 是非商业许可：不能商业打包。", file=sys.stderr)
        print("要免费发放请用 --price 0 之外的渠道；确实已获授权则加 --force 并留授权凭证。", file=sys.stderr)
        return 3

    md, listing = build_listing(manifest, platform, price, topic, batch)
    out_dir = Path(out) / str(manifest.get("slug") or topic.name) / platform
    out_dir.mkdir(parents=True, exist_ok=True)
    write_text_lf(out_dir / "listing.md", md)
    write_text_lf(out_dir / "listing.json", json.dumps(listing, ensure_ascii=False, indent=2) + "\n")

    m = listing["take_home"]
    print(f"已生成 {out_dir / 'listing.md'}")
    print(f"计价：{platform} 卖 {m['price']:.2f} → 平台费 {m['platform_fee']:.2f}"
          f" + 通道 {m['processor_fee']:.2f} → "
          f"提现摊 {m['payout_fee_estimate']:.2f}（按 {batch} 件/次）→ "
          f"到手 {m['net']:.2f}（{m['net_ratio']*100:.1f}%）")
    print(f"提现路径：{PLATFORMS[platform]['payout_cn']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dshpaper distribute", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--platform", default="creem", choices=sorted(PLATFORMS))
    parser.add_argument("--price", type=float, default=12.0, help="USD 单价")
    parser.add_argument("--out", default="dist")
    parser.add_argument("--force", action="store_true", help="override the non-commercial block")
    parser.add_argument("--batch", type=int, default=20, help="每次提现包含多少件，用于摊平固定提现费")
    args = parser.parse_args(argv)
    return run(args.manifest, args.platform, args.price, args.out, force=args.force, batch=args.batch)


if __name__ == "__main__":
    sys.exit(main())
