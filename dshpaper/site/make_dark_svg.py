#!/usr/bin/env python3
"""从浅色 SVG 生成暗色版本 - 纯标准库，无第三方依赖。

颜色映射按语义分组（红=旧方法/失败，绿=Nexus/成功，蓝=数据流，紫=拓扑），
暗版保持语义不变，只调整明度与对比度。
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from ..contract import write_text_lf

# 浅色 -> 暗色，按语义分组
COLOR_MAP = {
    # 通用文字
    "#2C2C2A": "#E8E8E4",
    "#888780": "#B0B0AB",
    # 红：旧方法 / 失败
    "#FCEBEB": "#381C1C",
    "#A32D2D": "#E88686",
    "#791F1F": "#F2ADAD",
    "#E24B4A": "#FF6B6B",
    "#F7C1C1": "#6B2A2A",
    "#501313": "#FFD5D5",
    # 绿：Nexus / 成功
    "#E1F5EE": "#14362C",
    "#0F6E56": "#79CFB2",
    "#085041": "#A9E5D1",
    "#9FE1CB": "#235444",
    "#04342C": "#D8F5EA",
    "#1D9E75": "#5FD3AC",
    # 蓝：数据流 / 顶点
    "#E6F1FB": "#16304C",
    "#0C447C": "#7FB2EA",
    "#185FA5": "#92C4F5",
    "#042C53": "#D2E7FF",
    "#85B7EB": "#2E5B85",
    "#378ADD": "#6AB4F5",
    # 紫：拓扑 /  latent
    "#EEEDFE": "#25224A",
    "#3C3489": "#A9A0F0",
    "#26215C": "#D6D1FF",
    "#534AB7": "#8F86E8",
    "#CECBF6": "#3B366B",
}


def convert(text: str) -> str:
    """保持 <text fill="#FFFFFF"> 为白色（红块上的字），rect 的白色改暗背景。"""
    out_lines = []
    for line in text.splitlines(keepends=True):
        if "<rect" in line and 'fill="#FFFFFF"' in line:
            line = line.replace('fill="#FFFFFF"', 'fill="#242A2E"')
        # 其余颜色统一替换（此时 text 里的 #FFFFFF 不在映射表，保持不变）
        for light, dark in COLOR_MAP.items():
            line = line.replace(light, dark)
        out_lines.append(line)
    return "".join(out_lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="dshpaper site dark-svg", description=__doc__)
    ap.add_argument("--src", required=True, help="浅色 SVG 所在目录")
    ap.add_argument("--out", required=True, help="暗色 SVG 输出目录")
    args = ap.parse_args(argv)

    src = Path(args.src)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    written = 0
    for f in sorted(src.glob("*.svg")):
        if f.stem.endswith(".dark"):
            continue
        text = f.read_text(encoding="utf-8")
        text = text.replace(
            "<svg viewBox=", '<svg data-theme="dark" viewBox=', 1
        )
        write_text_lf(out / f"{f.stem}.dark.svg", convert(text))  # 素材入库，必须锁 LF
        written += 1
        print(f"  {f.name} -> {f.stem}.dark.svg")

    print(f"暗版素材生成：{written} 个 -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
