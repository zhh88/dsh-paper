#!/usr/bin/env python3
"""Sparse-to-Complete 核心机制 L0 最小复现（纯标准库，无训练、无依赖）。

复现的是「机制」不是「模型」。论文三阶段里，只有第三阶段的前半段
（相机轨迹规划，§3.4）可以被纯几何算法完整复现——它不依赖扩散模型：

    信息增益 Gain(τ_j | τ_{j-1},...,τ_1) = | r_j \\ ∪_{l<j} r_l |            (Eq. 8)
    位姿距离 Dist(τ_1, τ_2) = w_t‖t_1-t_2‖_2 + w_r·arccos(2|q_1·q_2|²-1)   (Eq. 9)
    轨迹插入 {τ_k1,...,τ_k,...,τ_k2} = inter(τ_k1,τ_k) ∪ inter(τ_k,τ_k2)     (Eq. 10)

本脚本用一个 6×4×2.6 米的封闭房间做场景，把论文的三件事分别落成代码：

  1. 视锥 ∩ 表面采样点 = 相机对场景的覆盖集合（论文用球面采样近似，
     这里直接用表面点，等价且更容易核对）
  2. 贪心选相机：每步取信息增益最大的候选位姿，增益低于阈值就停
  3. 新相机与已接受相机中位姿最近的两个做插值（Eq. 10），把轨迹连起来

诚实边界（必读）：
  - 论文的 φ=0.1 是对「插入的整条轨迹」的信息增益设阈值；本复现把同一个
    阈值语义作用在「单个候选相机」的增益上。同一种判据，作用对象不同，
    因此这是机制示意，**不是**逐行复刻。
  - 论文用不透明物体遮挡与真实深度；本复现**不做遮挡判定**，只做视锥
    与距离/角度上限判断。所以覆盖率的绝对值被高估，但「规划 > 插值」
    的相对结论不依赖遮挡。
  - 不涉及扩散模型修复、LoRA 微调、一致性采样——那些部分无法用标准库
    诚实复现，本脚本不做任何相关声称。

运行：python repro_minimal.py [--artifacts DIR]
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

# ---------------- 0. 场景与相机模型 ----------------

ROOM = (6.0, 4.0, 2.6)          # 长、宽、高（米）
SURFACE_STEP = 0.4             # 表面采样间距（米）
FOV_H = math.radians(55.0)     # 水平视场角
FOV_V = math.radians(40.0)     # 垂直视场角
NEAR, FAR = 0.15, 4.0          # 有效深度区间（米）
GAIN_PHI = 0.1                 # 信息增益阈值（论文 φ=0.1）


def _grid(lo: float, hi: float, step: float) -> list[float]:
    n = int(round((hi - lo) / step))
    return [round(lo + i * step, 6) for i in range(n + 1)]


def room_surface(step: float = SURFACE_STEP) -> list[tuple[float, float, float]]:
    """在房间六个面上生成确定性采样点。顺序固定，便于哈希复算。"""
    lx, ly, lz = ROOM
    xs, ys, zs = _grid(0.0, lx, step), _grid(0.0, ly, step), _grid(0.0, lz, step)
    pts: list[tuple[float, float, float]] = []
    for x in xs:                       # 前后两面（y = 0 / ly）
        for z in zs:
            pts.append((x, 0.0, z))
            pts.append((x, ly, z))
    for x in xs:                       # 上下两面（z = 0 / lz）
        for y in ys:
            pts.append((x, y, 0.0))
            pts.append((x, y, lz))
    for y in ys:                       # 左右两面（x = 0 / lx）
        for z in zs:
            pts.append((0.0, y, z))
            pts.append((lx, y, z))
    return pts


def basis(yaw: float, pitch: float):
    """由偏航/俯仰角构造正交基 (forward, right, up)。

    约定：yaw 绕 z 轴（0 = +x 方向），pitch 抬头为正。
    """
    cp, sp = math.cos(pitch), math.sin(pitch)
    cy, sy = math.cos(yaw), math.sin(yaw)
    fwd = (cp * cy, cp * sy, sp)
    right = (-sy, cy, 0.0)             # 与 z 轴叉乘后归一化，天然单位向量
    up = (
        right[1] * fwd[2] - right[2] * fwd[1],
        right[2] * fwd[0] - right[0] * fwd[2],
        right[0] * fwd[1] - right[1] * fwd[0],
    )
    return fwd, right, up


def visible(cam, pt: tuple[float, float, float]) -> bool:
    """点是否落在相机视锥内（不做遮挡判定，见文件头边界说明）。"""
    pos, yaw, pitch = cam
    fwd, right, up = basis(yaw, pitch)
    d = (pt[0] - pos[0], pt[1] - pos[1], pt[2] - pos[2])
    depth = d[0] * fwd[0] + d[1] * fwd[1] + d[2] * fwd[2]
    if depth <= NEAR or depth >= FAR:
        return False
    x = d[0] * right[0] + d[1] * right[1] + d[2] * right[2]
    y = d[0] * up[0] + d[1] * up[1] + d[2] * up[2]
    return abs(x) <= depth * math.tan(FOV_H / 2) and abs(y) <= depth * math.tan(FOV_V / 2)


def coverage(points, cams) -> set[int]:
    """覆盖集合 = 至少被一台相机看见的表面点下标。"""
    seen: set[int] = set()
    for cam in cams:
        for i, pt in enumerate(points):
            if i not in seen and visible(cam, pt):
                seen.add(i)
    return seen


# ---------------- 1. 位姿距离与轨迹插值（Eq. 9 / Eq. 10） ----------------


def _quat(yaw: float, pitch: float) -> tuple[float, float, float, float]:
    """由 yaw/pitch 构造朝向四元数（仅用于夹角计算）。"""
    cy, sy = math.cos(yaw / 2), math.sin(yaw / 2)
    cp, sp = math.cos(pitch / 2), math.sin(pitch / 2)
    return (-sy * cp, cy * sp, sy * sp, cy * cp)


def pose_distance(a, b, wt: float = 1.0, wr: float = 1.0) -> float:
    """Eq. 9：平移欧氏距离 + 旋转夹角，权重可调。"""
    dt = math.dist(a[0], b[0])
    qa, qb = _quat(a[1], a[2]), _quat(b[1], b[2])
    dot = abs(sum(x * y for x, y in zip(qa, qb)))
    dot = min(1.0, max(-1.0, dot))
    return wt * dt + wr * math.acos(2.0 * dot * dot - 1.0)


def interpolate(a, b, n: int) -> list:
    """Eq. 10 的 inter(·)：位姿线性插值，n 为中间相机数。"""
    pa, ya, pia = a
    pb, yb, pib = b
    out = []
    for k in range(1, n + 1):
        t = k / (n + 1)
        pos = tuple(pa[i] + (pb[i] - pa[i]) * t for i in range(3))
        out.append((pos, ya + (yb - ya) * t, pia + (pib - pia) * t))
    return out


# ---------------- 2. 贪心轨迹规划（Algorithm 1 的骨架） ----------------


def candidate_cameras() -> list:
    """房间内的候选位姿栅格：位置 × 8 个偏航角 × 2 个俯仰角。"""
    cams = []
    for xi in (0.8, 2.2, 3.8, 5.2):
        for yi in (0.8, 2.0, 3.2):
            for zi in (1.1, 1.9):
                for k in range(8):
                    yaw = k * math.pi / 4
                    for pitch in (0.0, -0.25):
                        cams.append(((xi, yi, zi), yaw, pitch))
    return cams


def plan_trajectory(points, inputs, phi: float = GAIN_PHI, max_cams: int = 10):
    """贪心新增相机：每步取增益最大者，增益 ≤ phi·N 就停。

    返回 (accepted, history)；history 每项为 (step, cam, gain, total)。
    """
    total = len(points)
    accepted = list(inputs)
    seen = coverage(points, accepted)
    history: list = []
    budget = total * phi
    pool = candidate_cameras()

    for step in range(1, max_cams + 1):
        best, best_gain = None, 0
        for cam in pool:
            gain = len(coverage(points, [cam]) - seen)
            if gain > best_gain:
                best, best_gain = cam, gain
        if best is None or best_gain <= budget:
            break
        accepted.append(best)
        seen |= coverage(points, [best])
        history.append((step, best, best_gain, len(seen)))
        pool = [c for c in pool if c is not best]
    return accepted, history


def interpolate_ring(cams, n: int) -> list:
    """既有做法的基线：只在输入相机之间按环序插值，不新增场景外的视点。

    论文 §1 说的 "simple camera interpolation between the input views" 就是这个：
    新视点全部落在输入视点连线上，因此只能覆盖输入视角附近的区域。
    """
    out = list(cams)
    m = len(cams)
    for i in range(m):
        out.extend(interpolate(cams[i], cams[(i + 1) % m], n))
    return out


def link_planned(accepted, base_cams, n_interp: int = 2) -> list:
    """Eq. 10：每个新增相机与最近的现有相机插值连成轨迹。"""
    core = list(base_cams)
    extra: list = []
    for cam in accepted[len(base_cams):]:
        nearest = sorted(core, key=lambda c: pose_distance(c, cam))[:2]
        for neighbor in nearest:
            extra.extend(interpolate(neighbor, cam, n_interp))
        core.append(cam)
    return list(accepted) + extra


# ---------------- 3. 演示与断言 ----------------


def demo() -> dict:
    """跑一遍：输入相机 vs 仅插值 vs 规划后插值，三种覆盖率对照。"""
    pts = room_surface()
    n = len(pts)

    inputs = [
        ((1.0, 1.0, 1.4), math.radians(35), -0.20),
        ((5.0, 1.0, 1.4), math.radians(145), -0.20),
        ((1.0, 3.0, 1.4), math.radians(-35), -0.20),
        ((5.0, 3.0, 1.4), math.radians(215), -0.20),
    ]

    base = coverage(pts, inputs)
    naive = interpolate_ring(inputs, 2)          # 既有做法：只在输入间插值
    naive_cov = coverage(pts, naive)

    accepted, history = plan_trajectory(pts, inputs)
    planned = link_planned(accepted, inputs, n_interp=2)
    planned_cov = coverage(pts, planned)

    print("=== Sparse-to-Complete 轨迹规划机制复现 ===")
    print(f"场景：{ROOM[0]:.0f}×{ROOM[1]:.0f}×{ROOM[2]:.1f} m 封闭房间，"
          f"表面采样 {n} 点（间距 {SURFACE_STEP} m）")
    print(f"输入相机 {len(inputs)} 台，视场 {math.degrees(FOV_H):.0f}°×"
          f"{math.degrees(FOV_V):.0f}°，有效深度 {NEAR}–{FAR} m")
    print(f"覆盖率（输入）        = {len(base):4d}/{n} = {len(base)/n*100:5.1f}%")
    print(f"覆盖率（输入间插值）  = {len(naive_cov):4d}/{n} = {len(naive_cov)/n*100:5.1f}%"
          f"  （{len(naive)} 台相机）")
    print(f"覆盖率（规划+插值）   = {len(planned_cov):4d}/{n} = {len(planned_cov)/n*100:5.1f}%")
    print(f"新增相机 {len(accepted) - len(inputs)} 台，轨迹相机共 {len(planned)} 台")
    print(f"规划相对输入间插值的增益 = +{len(planned_cov) - len(naive_cov)} 点"
          f"（+{(len(planned_cov) - len(naive_cov))/n*100:.1f} 个百分点）")

    print(f"\n=== 贪心每一步的信息增益（阈值 = {GAIN_PHI*100:.0f}% × {n} = "
          f"{n*GAIN_PHI:.1f} 点）===")
    for step, cam, gain, total in history:
        pos, yaw, pitch = cam
        print(f"  第 {step} 步：位置({pos[0]:.1f},{pos[1]:.1f},{pos[2]:.1f}) "
              f"偏航{math.degrees(yaw):5.0f}° 俯仰{math.degrees(pitch):5.0f}° "
              f"→ 新增 {gain:3d} 点，累计 {total}/{n}")

    assert len(planned_cov) > len(naive_cov), "规划应当比只在输入间插值覆盖更多"
    assert all(g > n * GAIN_PHI for _, _, g, _ in history), "每一步增益都必须高于阈值"
    assert coverage(pts, inputs) <= coverage(pts, accepted), "新增相机只能扩大覆盖集"

    print("\n说明：本复现验证覆盖计量与贪心规划两套机制；不涉及扩散模型修复与"
          "LoRA 微调，不代表论文的重建画质。")
    return {"n": n, "base": len(base), "naive": len(naive_cov),
            "planned": len(planned_cov), "history": history,
            "inputs": inputs, "accepted": accepted, "planned_cams": planned}


# ---------------- 4. 确定性图表产物（供视觉门禁双跑） ----------------


def _to_px(x: float, y: float) -> tuple[float, float]:
    """房间 6×4 m → 画布 640×427 区域，留 80 px 边距。"""
    return (80 + x / ROOM[0] * 640, 500 - y / ROOM[1] * 427)


def _draw_cam(svg: list[str], cam, color: str, label: str) -> None:
    pos, yaw, pitch = cam
    px, py = _to_px(pos[0], pos[1])
    fwd, _right, _up = basis(yaw, pitch)
    tip = _to_px(pos[0] + fwd[0] * 0.9, pos[1] + fwd[1] * 0.9)
    svg.append(f'  <line x1="{px:.1f}" y1="{py:.1f}" x2="{tip[0]:.1f}" y2="{tip[1]:.1f}" '
               f'stroke="{color}" stroke-width="2"/>')
    svg.append(f'  <circle cx="{px:.1f}" cy="{py:.1f}" r="6" fill="{color}"/>')
    svg.append(f'  <text x="{px+8:.1f}" y="{py-8:.1f}" font-family="sans-serif" '
               f'font-size="11" fill="{color}">{label}</text>')


def write_artifacts(out_dir: str, data: dict | None = None) -> tuple[Path, Path]:
    """输出 figure.svg + figure.ppm：房间俯视图，覆盖点与相机位姿。"""
    data = data or demo()
    pts = room_surface()
    covered = coverage(pts, data["planned_cams"])
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 600" width="800" height="600">',
        '  <rect x="0" y="0" width="800" height="600" fill="#FFFFFF"/>',
        '  <text x="40" y="42" font-family="sans-serif" font-size="20" fill="#111111">'
        'S2C-3D camera trajectory planning (L0, deterministic)</text>',
        '  <text x="40" y="68" font-family="sans-serif" font-size="13" fill="#444444">'
        f'room {ROOM[0]:.0f}x{ROOM[1]:.0f}x{ROOM[2]:.1f} m | surface points {data["n"]} | '
        f'coverage {data["planned"]}/{data["n"]}</text>',
        '  <rect x="80" y="73" width="640" height="427" fill="#FAFAFA" '
        'stroke="#333333" stroke-width="2"/>',
    ]
    for i, (x, y, _z) in enumerate(pts):
        px, py = _to_px(x, y)
        fill = "#1D7A3C" if i in covered else "#B8B8B8"
        svg.append(f'  <rect x="{px-2.5:.1f}" y="{py-2.5:.1f}" width="5" height="5" '
                   f'fill="{fill}"/>')
    for idx, cam in enumerate(data["inputs"]):
        _draw_cam(svg, cam, "#185FA5", f"in{idx+1}")
    for idx, cam in enumerate(data["accepted"][len(data["inputs"]):]):
        _draw_cam(svg, cam, "#B45309", f"p{idx+1}")
    svg += [
        '  <text x="80" y="556" font-family="sans-serif" font-size="13" fill="#185FA5">'
        'circle = input camera</text>',
        '  <text x="300" y="556" font-family="sans-serif" font-size="13" fill="#B45309">'
        'circle = planned camera</text>',
        '  <text x="545" y="556" font-family="sans-serif" font-size="13" fill="#1D7A3C">'
        'sq = covered</text>',
        '</svg>',
        '',
    ]
    svg_path = out / "figure.svg"
    svg_path.write_text("\n".join(svg), encoding="utf-8")

    ppm_path = out / "figure.ppm"
    ppm_path.write_bytes(b"P6\n800 600\n255\n" + _ppm_pixels(pts, covered))
    return svg_path, ppm_path


def _ppm_pixels(pts, covered: set[int]) -> bytes:
    """纯几何绘制，无随机数：同一输入必然得到同一字节流。"""
    w, h = 800, 600
    buf = bytearray(b"\xff" * (w * h * 3))

    def put(x: int, y: int, rgb: tuple[int, int, int], r: int = 2) -> None:
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if dx * dx + dy * dy > r * r:
                    continue
                xx, yy = x + dx, y + dy
                if 0 <= xx < w and 0 <= yy < h:
                    o = (yy * w + xx) * 3
                    buf[o:o + 3] = bytes(rgb)

    x0, y0 = _to_px(0.0, ROOM[1])
    x1, y1 = _to_px(ROOM[0], 0.0)
    for x in range(int(x0), int(x1) + 1):
        put(x, int(y0), (60, 60, 60), 1)
        put(x, int(y1), (60, 60, 60), 1)
    for y in range(int(y0), int(y1) + 1):
        put(int(x0), y, (60, 60, 60), 1)
        put(int(x1), y, (60, 60, 60), 1)
    for i, pt in enumerate(pts):
        px, py = _to_px(pt[0], pt[1])
        put(int(px), int(py), (29, 122, 60) if i in covered else (200, 200, 200), 2)
    return bytes(buf)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", metavar="DIR",
                        help="输出确定性 figure.svg / figure.ppm（视觉门禁双跑用）")
    args = parser.parse_args()
    data = demo()
    if args.artifacts:
        svg_path, ppm_path = write_artifacts(args.artifacts, data)
        print(f"\n[artifacts] {svg_path}")
        print(f"[artifacts] {ppm_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
