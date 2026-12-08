#!/usr/bin/env python3
"""TSDF Surface Verification 核心机制 L0 最小复现（纯标准库，无依赖）。

复现的是「机制」不是「论文系统」：
  1. 投影式 TSDF 融合 + 截断（论文式 4）
  2. zero-crossing 线性插值定位 + 修正法线模板（论文式 7，单侧/双侧）
  3. crossing 可见性投票（式 5 hit / free-space，式 6 保留规则）
  4. first-hit 评分 A_tau / coverage C / premature P_10（论文式 9）
  5. 保守圆盘投影边界（论文式 8，Cauchy-Schwarz）

所有数值都是可手工核对的构造值，不冒充论文实测结果。
运行：python repro_minimal.py
视觉门禁：python repro_minimal.py --artifacts DIR  （写 figure.svg / figure.ppm）
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

# ---------------- 1. TSDF 融合与截断 ----------------


def clip(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x


def tsdf_contribution(z_depth: float, axial: float, mu: float) -> float:
    """论文式 4：F_ip(q) = clip(z_ip - a_i^T (q - t_i), -mu, mu)。

    z_depth 是观测深度，axial 是体素到相机的轴向距离；差值为负表示体素在表面之前。
    """
    return clip(z_depth - axial, -mu, mu)


def fuse(observations: list[tuple[float, float, float]]) -> float:
    """加权融合：F(q) = sum w F / sum w。observations = (F, w)。"""
    num = sum(f * w for f, w in observations)
    den = sum(w for _f, w in observations)
    return num / den if den else 0.0


def crossing_position(f0: float, f1: float, v: float) -> float:
    """zero-crossing 插值：alpha = F0/(F0-F1)，位置 = alpha * v（论文式 3.5）。"""
    assert (f0 < 0 <= f1) or (f1 < 0 <= f0), "要求符号变化"
    alpha = f0 / (f0 - f1)
    return alpha * v


# ---------------- 2. 修正法线模板（论文式 7，核心贡献） ----------------


def derivative_1d(f_minus: float | None, f0: float, f_plus: float | None,
                  v: float) -> float | None:
    """单侧 / 双侧差分。

    返回 None 表示该轴两端都未观测（该分量置零）。
    双侧跨度 2v，单侧跨度 v —— 这正是论文修正模板与朴素中心差别的区别。
    """
    if f_minus is None and f_plus is None:
        return None
    if f_minus is None:
        return (f_plus - f0) / v  # type: ignore[operator]
    if f_plus is None:
        return (f0 - f_minus) / v
    return (f_plus - f_minus) / (2.0 * v)


def interpolate_derivative(d0: float | None, d1: float | None, alpha: float,
                           chord: float) -> float:
    """两端导数按 (1-alpha, alpha) 插值；只有一端有值就用那一端；符号冲突用弦。"""
    if d0 is not None and d1 is not None:
        if d0 * chord < 0 or d1 * chord < 0:  # 符号不一致 → 回退到边弦
            return chord
        return (1.0 - alpha) * d0 + alpha * d1
    if d0 is not None:
        return d0
    if d1 is not None:
        return d1
    return chord


def crossing_normal(f0: float, f1: float, v: float, axis: int,
                    neighbors0: dict[int, tuple[float | None, float | None]],
                    neighbors1: dict[int, tuple[float | None, float | None]]) -> tuple[float, ...]:
    """论文式 7：逐轴差分 → 插值 → 归一化，主轴用边弦兜底。"""
    alpha = f0 / (f0 - f1)
    chord = (f1 - f0) / v
    normal: list[float] = []
    for k in (0, 1, 2):
        if k == axis:
            normal.append(chord)
            continue
        m0, p0 = neighbors0.get(k, (None, None))
        m1, p1 = neighbors1.get(k, (None, None))
        d0 = derivative_1d(m0, f0, p0, v)
        d1 = derivative_1d(m1, f1, p1, v)
        normal.append(interpolate_derivative(d0, d1, alpha, chord))
    length = math.sqrt(sum(c * c for c in normal))
    return tuple(c / length for c in normal) if length else (0.0, 0.0, 0.0)


# ---------------- 3. crossing 可见性投票（论文式 5 / 6） ----------------


def hit_margin(sigma: float) -> float:
    """论文式 5：delta_i = .019 + clip(.68 sigma, .011, .056)。"""
    return 0.019 + clip(0.68 * sigma, 0.011, 0.056)


def free_margin(s_max: float) -> float:
    """论文式 5：eta_i = .025 + clip(.77 S, .014, .080)。"""
    return 0.025 + clip(0.77 * s_max, 0.014, 0.080)


def crossing_retained(h: int, f_free: int) -> bool:
    """论文式 6：[H>=2 或 (H=1 且 Ffree=0)] 且 [Ffree<=1 或 2 Ffree<=H]。"""
    return (h >= 2 or (h == 1 and f_free == 0)) and (f_free <= 1 or 2 * f_free <= h)


def visibility_votes(z_q: float, views: list[dict]) -> tuple[int, int]:
    """对每个能看见 crossing 的视图累计 hit 与 free-space 票。

    view = {D, c, sigma, n, L, S}：测深、置信度、噪声尺度、邻域有效像素数、
    邻域最低可靠深度、邻域最大噪声尺度。
    """
    h = 0
    f_free = 0
    for view in views:
        if view["c"] >= 0.66 and abs(view["D"] - z_q) <= hit_margin(view["sigma"]):
            h += 1
        if view["n"] >= 6 and view["L"] - z_q > free_margin(view["S"]):
            f_free += 1
    return h, f_free


# ---------------- 4. first-hit 指标（论文式 9） ----------------


def first_hit_metrics(predictions: list[float | None], references: list[float],
                      tau: float = 0.05) -> dict:
    """C / A_tau / P_10。缺失预测计入分母但不进任何分子。"""
    assert len(predictions) == len(references)
    n = len(references)
    c = sum(1 for p in predictions if p is not None) / n
    a = sum(1 for p, r in zip(predictions, references)
            if p is not None and abs(p - r) <= tau) / n
    p10 = sum(1 for p, r in zip(predictions, references)
              if p is not None and p < r - 0.10) / n
    return {"C": c, "A_tau": a, "P_10": p10}


# ---------------- 5. 保守圆盘投影边界（论文式 8） ----------------


def projection_margin(f: float, r: float, x: float, y: float,
                      z: float) -> tuple[float, float] | None:
    """b_x = f r sqrt(1+(x/z)^2)/(z-r)，b_y 同理；z<=r 返回 None（覆盖整幅图）。"""
    if z <= r:
        return None
    bx = f * r * math.sqrt(1.0 + (x / z) ** 2) / (z - r)
    by = f * r * math.sqrt(1.0 + (y / z) ** 2) / (z - r)
    return bx, by


def cauchy_schwarz_holds(dx: float, dy: float, dz: float, x: float, y: float,
                         z: float, r: float, f: float) -> bool:
    """验证式 8 的推导：任意圆盘偏移 ||Delta||<=r 时投影偏移不越界。"""
    numerator = f * abs(dx - (x / z) * dz)
    bound = f * r * math.sqrt(1.0 + (x / z) ** 2)
    return numerator <= bound + 1e-9 and math.sqrt(dx * dx + dy * dy + dz * dz) <= r + 1e-9


# ---------------- demo ----------------


def demo_fusion() -> None:
    mu = 2.49
    contribs = [
        (tsdf_contribution(3.0, 2.9, mu), 1.0),
        (tsdf_contribution(3.0, 3.1, mu), 1.0),
        (tsdf_contribution(3.0, 3.2, mu), 1.0),
    ]
    print("\n[1] TSDF 融合与截断（论文式 4，mu=2.49 体素）")
    print(f"  单条贡献：{contribs[0][0]:.3f}, {contribs[1][0]:.3f}, {contribs[2][0]:.3f}")
    print(f"  加权融合 F(q) = {fuse(contribs):.3f}")
    x = crossing_position(-0.20, 0.30, 0.035)
    print(f"  crossing 插值：alpha={-0.20 / (-0.20 - 0.30):.3f} → 位置 {x:.5f} m（网格 3.5cm）")


def demo_normals() -> None:
    # 倾斜平面 F = x + y - c，主轴 z。单侧观测 → 单侧差分，跨度 v（非 2v）。
    v = 1.0
    f0, f1 = -0.4, 0.6
    n = crossing_normal(
        f0, f1, v, axis=2,
        neighbors0={0: (None, None), 1: (None, 0.2)},   # y+ 观测，y- 缺失
        neighbors1={0: (None, None), 1: (None, 1.2)},
    )
    print("\n[2] 修正法线模板（论文式 7，核心贡献）")
    print(f"  crossing 法线（归一化）= {tuple(round(c, 3) for c in n)}")
    print("  主轴用边弦 (F1-F0)/v；副轴单侧观测用 v 跨度、双侧用 2v 跨度")
    print("  论文：倾斜仿射场上原模板 15.79°，修正模板 0°")


def demo_votes() -> None:
    z_q = 3.0
    views = [
        {"D": 3.01, "c": 0.90, "sigma": 0.02, "n": 9, "L": 3.00, "S": 0.02},  # hit
        {"D": 3.02, "c": 0.80, "sigma": 0.03, "n": 9, "L": 3.00, "S": 0.03},  # hit
        {"D": 3.50, "c": 0.90, "sigma": 0.02, "n": 9, "L": 3.50, "S": 0.02},  # free 违例
    ]
    h, f_free = visibility_votes(z_q, views)
    print("\n[3] crossing 可见性投票（论文式 5 / 6）")
    print(f"  delta={hit_margin(0.02):.3f} m, eta={free_margin(0.02):.3f} m")
    print(f"  H={h}, Ffree={f_free}, 保留={crossing_retained(h, f_free)}")
    print("  第三个视图邻域最近表面比 crossing 更深 → crossing 落在观测自由空间里 → free 违例")


def demo_metrics() -> None:
    predictions = [3.01, 3.04, None, 2.80, 3.00]
    references = [3.00, 3.10, 3.20, 3.00, 2.95]
    m = first_hit_metrics(predictions, references)
    print("\n[4] first-hit 评分（论文式 9）")
    for k, v in m.items():
        print(f"  {k} = {v * 100:.2f}%")


def demo_projection() -> None:
    margin = projection_margin(f=700.0, r=0.05, x=0.30, y=0.10, z=1.5)
    print("\n[5] 保守圆盘投影边界（论文式 8，Cauchy-Schwarz）")
    print(f"  b_x, b_y = {tuple(round(v, 2) for v in margin)} px（z>r）")
    print(f"  z<=r 时覆盖整图：{projection_margin(700.0, 0.05, 0.0, 0.0, 0.04) is None}")
    ok = all(cauchy_schwarz_holds(dx, dy, dz, 0.30, 0.10, 1.5, 0.05, 700.0)
             for dx, dy, dz in [(0.05, 0, 0), (0, 0.05, 0), (0.03, 0.04, 0)])
    print(f"  偏移不越界（Cauchy-Schwarz）抽验：{ok}")


# ---------------- 6. 视觉门禁产物（标准库，确定性） ----------------

WIDTH, HEIGHT = 800, 600


def _ppm_pixels() -> bytes:
    """白底 + 视锥轴 + 一条真表面 + crossings/early-hit 点，确定性。"""
    buf = bytearray(b"\xff" * (WIDTH * HEIGHT * 3))

    def put(x: int, y: int, value: int = 0) -> None:
        if 0 <= x < WIDTH and 0 <= y < HEIGHT:
            off = (y * WIDTH + x) * 3
            buf[off] = buf[off + 1] = buf[off + 2] = value

    for x in range(WIDTH):
        put(x, HEIGHT // 2, 40)
    for y in range(HEIGHT):
        put(WIDTH // 2, y, 40)
    for x in range(WIDTH):  # 真表面
        y = int(HEIGHT / 2 - 0.55 * (x - WIDTH / 2))
        put(x, y, 20)
    for cx, cy in [(220, 180), (300, 120), (520, 200), (610, 140)]:  # early hit
        for dy in range(-9, 10):
            for dx in range(-9, 10):
                if dx * dx + dy * dy <= 81:
                    put(cx + dx, cy + dy, 90)
    for cx, cy in [(240, 430), (330, 470), (560, 410), (650, 450)]:  # verified
        for dy in range(-7, 8):
            for dx in range(-7, 8):
                if dx * dx + dy * dy <= 49:
                    put(cx + dx, cy + dy, 15)
    return bytes(buf)


def write_artifacts(out_dir: str) -> tuple[Path, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 600" width="800" height="600">',
        '  <rect x="0" y="0" width="800" height="600" fill="#ffffff"/>',
        '  <line x1="400" y1="20" x2="400" y2="580" stroke="#282828" stroke-width="2"/>',
        '  <line x1="20" y1="300" x2="780" y2="300" stroke="#282828" stroke-width="2"/>',
        '  <line x1="60" y1="490" x2="740" y2="110" stroke="#141414" stroke-width="3"/>',
    ]
    for cx, cy in [(220, 180), (300, 120), (520, 200), (610, 140)]:
        svg.append(f'  <circle cx="{cx}" cy="{cy}" r="9" fill="#5a5a5a"/>')
    for cx, cy in [(240, 430), (330, 470), (560, 410), (650, 450)]:
        svg.append(f'  <circle cx="{cx}" cy="{cy}" r="7" fill="#0f0f0f"/>')
    svg += [
        '  <text x="40" y="46" font-family="sans-serif" font-size="18" fill="#111111">TSDF crossing verification (L0, deterministic)</text>',
        '  <text x="40" y="70" font-family="sans-serif" font-size="14" fill="#333333">keep = [H&gt;=2 or (H=1 and Ffree=0)] and [Ffree&lt;=1 or 2Ffree&lt;=H]</text>',
        '</svg>', '',
    ]
    svg_path = out / "figure.svg"
    ppm_path = out / "figure.ppm"
    svg_path.write_text("\n".join(svg), encoding="utf-8")
    ppm_path.write_bytes(b"P6\n800 600\n255\n" + _ppm_pixels())
    return svg_path, ppm_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", metavar="DIR",
                        help="输出确定性 figure.svg / figure.ppm 到指定目录（视觉门禁双跑用）")
    args = parser.parse_args()
    print("TSDF Surface Verification 核心机制 L0 复现 · 纯标准库 · 非论文系统")
    demo_fusion()
    demo_normals()
    demo_votes()
    demo_metrics()
    demo_projection()
    if args.artifacts:
        svg_path, ppm_path = write_artifacts(args.artifacts)
        print(f"\n[artifacts] {svg_path}")
        print(f"[artifacts] {ppm_path}")
    print("\n说明：本脚本验证机制的数学行为，不代表论文的重建精度或训练结果。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
