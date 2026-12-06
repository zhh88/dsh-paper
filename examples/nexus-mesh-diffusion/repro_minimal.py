#!/usr/bin/env python3
"""Nexus 核心机制 L0 最小复现（纯标准库，无训练、无依赖）。

复现的是「机制」不是「模型」：
  1. 八叉树坐标量化 + 粗到细占用传播（D 可配）
  2. 一阶 Spacetime Interval 判边，并与欧氏距离对照
  3. 二阶 Spacetime Interval 判面 + 边优先三元闭环搜索

所有数值都是可手工核对的构造值，不冒充论文训练结果。
运行：python repro_minimal.py
"""

from __future__ import annotations

import argparse
from itertools import combinations
from pathlib import Path

# ---------------- 1. 八叉树量化与粗到细传播 ----------------


def quantize(point: tuple[float, float, float], depth: int) -> tuple[int, int, int]:
    """把 [-1,1] 坐标量化为 D 位整数格，等价于论文 D=9 → [0,511]。"""
    level = (1 << depth) - 1
    return tuple(int(round((v + 1.0) / 2.0 * level)) for v in point)


def octree_path(cell: tuple[int, int, int], depth: int) -> list[int]:
    """返回从根到叶每一层的八分体编号 0..7（三位分别表示 x/y/z 的 0/1）。"""
    path: list[int] = []
    for d in range(depth - 1, -1, -1):
        bit = 1 << d
        octant = (
            ((cell[0] & bit) > 0) * 4
            + ((cell[1] & bit) > 0) * 2
            + ((cell[2] & bit) > 0) * 1
        )
        path.append(octant)
    return path


def coarse_to_fine(points: list[tuple[float, float, float]], depth: int) -> dict:
    """模拟逐层占用传播：只有父节点被占用的分支才继续细分。"""
    cells = [quantize(p, depth) for p in points]
    paths = [octree_path(c, depth) for c in cells]
    occupied: set[tuple[int, ...]] = set()
    per_level: list[int] = []
    for d in range(depth):
        for path in paths:
            occupied.add(tuple(path[: d + 1]))
        per_level.append(len(occupied))
    return {
        "cells": cells,
        "occupied": occupied,
        "per_level": per_level,
        "final_vertices": len(set(cells)),
    }


def ascii_octree(tree: dict, depth: int) -> list[str]:
    """用文本画出每层占用格子数的增长（不依赖图形库）。"""
    lines = []
    for d, count in enumerate(tree["per_level"]):
        bar = "#" * min(40, count)
        lines.append(f"  d={d:<2} |{bar:<40}| {count}")
    return lines


# ---------------- 2. 一阶 Spacetime Interval 判边 ----------------


def euclidean_sq(z_u: tuple[float, ...], z_v: tuple[float, ...]) -> float:
    return sum((a - b) ** 2 for a, b in zip(z_u, z_v))


def spacetime_1st(
    z_u: tuple[float, ...], z_v: tuple[float, ...], spatial_dim: int
) -> float:
    """论文式 3: d(u,v) = ||s_u - s_v||^2 - ||t_u - t_v||^2。

    z = [s, t]，前 spatial_dim 维是空间分量，其余是时间分量。
    d > 0 判为有边（类空间隔）。
    """
    s_sq = sum((a - b) ** 2 for a, b in zip(z_u[:spatial_dim], z_v[:spatial_dim]))
    t_sq = sum(
        (a - b) ** 2
        for a, b in zip(z_u[spatial_dim:], z_v[spatial_dim:])
    )
    return s_sq - t_sq


# ---------------- 3. 二阶 Spacetime Interval 判面 ----------------


def squared_area_sq(
    z_u: tuple[float, ...],
    z_v: tuple[float, ...],
    z_w: tuple[float, ...],
) -> float:
    """论文式 4: ||z_uw||^2 ||z_vw||^2 - <z_uw, z_vw>^2 = 4 * A^2。"""
    uw = [a - c for a, c in zip(z_u, z_w)]
    vw = [b - c for b, c in zip(z_v, z_w)]
    uw2 = sum(x * x for x in uw)
    vw2 = sum(x * x for x in vw)
    dot = sum(a * b for a, b in zip(uw, vw))
    return uw2 * vw2 - dot * dot


def spacetime_2nd(
    z_u: tuple[float, ...],
    z_v: tuple[float, ...],
    z_w: tuple[float, ...],
    spatial_dim: int,
) -> float:
    """论文式 5: d(u,v,w) = A_s^2 - A_t^2，> 0 判为有面。"""
    sa = squared_area_sq(z_u[:spatial_dim], z_v[:spatial_dim], z_w[:spatial_dim])
    ta = squared_area_sq(z_u[spatial_dim:], z_v[spatial_dim:], z_w[spatial_dim:])
    return sa - ta


def recover_edges(
    embeddings: dict[str, tuple[float, ...]], spatial_dim: int, threshold: float = 0.0
) -> list[tuple[str, str]]:
    """对所有点对算一阶区间，d > threshold 判为有边。"""
    edges = []
    for u, v in combinations(sorted(embeddings), 2):
        if spacetime_1st(embeddings[u], embeddings[v], spatial_dim) > threshold:
            edges.append((u, v))
    return edges


def recover_faces(
    embeddings: dict[str, tuple[float, ...]],
    edges: list[tuple[str, str]],
    spatial_dim: int,
    threshold: float = 0.0,
) -> list[tuple[str, str, str]]:
    """边优先：只在已确认的边图里找三元闭环，再用二阶区间验证。"""
    adjacency: dict[str, set[str]] = {k: set() for k in embeddings}
    for u, v in edges:
        adjacency[u].add(v)
        adjacency[v].add(u)
    faces = []
    for u, v, w in combinations(sorted(embeddings), 3):
        if v not in adjacency[u] or w not in adjacency[u] or w not in adjacency[v]:
            continue
        if spacetime_2nd(embeddings[u], embeddings[v], embeddings[w], spatial_dim) > threshold:
            faces.append((u, v, w))
    return faces


# ---------------- 4. 演示 ----------------


def demo_octree(depth: int) -> None:
    points = [
        (0.0, 0.0, 0.0),
        (0.62, 0.1, -0.2),
        (0.66, 0.14, -0.17),
        (-0.8, 0.7, 0.3),
        (-0.79, 0.71, 0.31),
    ]
    tree = coarse_to_fine(points, depth)
    print(f"[1] 八叉树粗到细（D={depth}，坐标量化到 [0,{(1 << depth) - 1}]）")
    for line in ascii_octree(tree, depth):
        print(line)
    print(f"  量化格心：{tree['cells']}")
    print(f"  最细层唯一顶点数：{tree['final_vertices']}（重合点自动去重）")


def demo_edge() -> None:
    # 构造对照：
    #   u-v 真有边，空间距离较大（0.6）
    #   u-w 真无边，空间距离更小（0.2），但时间分量很大 → 区间为负
    emb = {
        "u": (0.0, 0.0, 0.0, 0.0),
        "v": (0.6, 0.0, 0.0, 0.0),
        "w": (0.1, 0.0, 0.8, 0.8),
    }
    print("\n[2] 一阶区间判边 vs 纯空间距离（空间 2 维 / 时间 2 维）")
    print("  构造：u-v 真有边（空间距 0.6）；u-w 真无边（空间距 0.2，更近）")
    for a, b in [("u", "v"), ("u", "w")]:
        spatial_dist = euclidean_sq(emb[a][:2], emb[b][:2])
        full_dist = euclidean_sq(emb[a], emb[b])
        interval = spacetime_1st(emb[a], emb[b], spatial_dim=2)
        verdict = "有边" if interval > 0 else "无边"
        print(
            f"  {a}-{b}: 空间距²={spatial_dist:5.3f} | 全维欧氏²={full_dist:5.3f}"
            f" | 区间={interval:7.3f} → {verdict}"
        )
    print("  结论：u-w 空间上更近，若只看空间距离会误连；")
    print("        Minkowski 减法用时间分量吸收畸变，正确判为无边。")


def demo_face() -> None:
    # 用嵌入构造「空间近、时间也小」的四个点 → 两两成边，构成 K4（四面体骨架）。
    # 这里嵌入是拓扑潜变量，不是欧氏坐标；所以空间分量取值独立于几何位置。
    emb = {
        "0": (0.0, 0.0, 0.0, 0.0),
        "1": (1.0, 0.0, 0.1, 0.0),
        "2": (0.0, 1.0, 0.0, 0.1),
        "3": (1.0, 1.0, 0.1, 0.1),
        # 假点：空间上贴着 0，但时间分量很大 → 与所有点均为类时间隔，无边
        "x": (0.1, 0.1, 3.0, 3.0),
    }
    edges = recover_edges(emb, spatial_dim=2)
    faces = recover_faces(emb, edges, spatial_dim=2)
    print("\n[3] 二阶区间判面（边优先：O(|V|²) → 三元闭环 → 二阶验证）")
    print(f"  检出边：{edges}")
    print(f"  检出面：{faces}")
    print("  真值：K4 共 6 条边、4 个三角形；x 无边故不会进入任何面候选。")
    print("  注意：嵌入是拓扑潜变量，空间分量不等于网格的物理坐标。")


# ---------------- 5. 视觉门禁产物（标准库，确定性） ----------------

WIDTH, HEIGHT = 800, 600


def _ppm_pixels() -> bytes:
    """生成确定性 P6 像素流：白底 + 坐标轴 + 分界线 + 固定样本点。"""
    buf = bytearray(b"\xff" * (WIDTH * HEIGHT * 3))

    def put(x: int, y: int, value: int = 0) -> None:
        if 0 <= x < WIDTH and 0 <= y < HEIGHT:
            offset = (y * WIDTH + x) * 3
            buf[offset] = value
            buf[offset + 1] = value
            buf[offset + 2] = value

    for x in range(WIDTH):
        put(x, HEIGHT // 2, 40)
    for y in range(HEIGHT):
        put(WIDTH // 2, y, 40)
    for x in range(WIDTH):
        y = int(HEIGHT / 2 - 0.55 * (x - WIDTH / 2))
        put(x, y, 20)

    samples = [
        (220, 180), (300, 120), (520, 200), (610, 140),
        (240, 430), (330, 470), (560, 410), (650, 450),
    ]
    for cx, cy in samples:
        for dy in range(-9, 10):
            for dx in range(-9, 10):
                if dx * dx + dy * dy <= 81:
                    put(cx + dx, cy + dy, 15)
    return bytes(buf)


def write_artifacts(out_dir: str) -> tuple[Path, Path]:
    """输出 figure.svg + figure.ppm，供 gate_visual_determinism 双跑校验。"""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    svg_lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 600" width="800" height="600">',
        '  <rect x="0" y="0" width="800" height="600" fill="#ffffff"/>',
        '  <line x1="400" y1="20" x2="400" y2="580" stroke="#282828" stroke-width="2"/>',
        '  <line x1="20" y1="300" x2="780" y2="300" stroke="#282828" stroke-width="2"/>',
        '  <line x1="60" y1="490" x2="740" y2="110" stroke="#0f0f0f" stroke-width="3"/>',
    ]
    samples = [
        (220, 180), (300, 120), (520, 200), (610, 140),
        (240, 430), (330, 470), (560, 410), (650, 450),
    ]
    for cx, cy in samples:
        svg_lines.append(f'  <circle cx="{cx}" cy="{cy}" r="9" fill="#0f0f0f"/>')
    svg_lines += [
        '  <text x="40" y="46" font-family="sans-serif" font-size="18" fill="#111111">Nexus spacetime interval (L0, deterministic)</text>',
        '  <text x="40" y="70" font-family="sans-serif" font-size="14" fill="#333333">edge = ||ds||^2 - ||dt||^2 &gt; 0</text>',
        '</svg>',
        '',
    ]
    svg_path = out / "figure.svg"
    ppm_path = out / "figure.ppm"
    svg_path.write_text("\n".join(svg_lines), encoding="utf-8")
    ppm_path.write_bytes(b"P6\n800 600\n255\n" + _ppm_pixels())
    return svg_path, ppm_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--depth", type=int, default=4, help="八叉树深度（论文 D=9）")
    parser.add_argument(
        "--artifacts",
        metavar="DIR",
        help="输出确定性 figure.svg / figure.ppm 到指定目录（视觉门禁双跑用）",
    )
    args = parser.parse_args()
    print("Nexus 核心机制 L0 复现 · 纯标准库 · 非训练模型")
    demo_octree(args.depth)
    demo_edge()
    demo_face()
    if args.artifacts:
        svg_path, ppm_path = write_artifacts(args.artifacts)
        print(f"\n[artifacts] {svg_path}")
        print(f"[artifacts] {ppm_path}")
    print("\n说明：本脚本验证机制的数学行为，不代表论文训练模型的生成质量。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
