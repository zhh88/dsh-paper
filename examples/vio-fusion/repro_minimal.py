"""L0 零依赖最小复现：2D 相似变换参数恢复与残差/噪声分离演示。

纯 Python 标准库（cmath），可直接 python repro_minimal.py 运行。
演示两条纪律：
  1. apply 签名为 (c, d)，不是 (M, t)；
  2. 算法残差与控制点噪声分开报告。
"""

import cmath
import math

# 真值参数（复系数 c = scale * e^{i*theta}，平移 d）
TRUE_C = 1.5 * cmath.exp(1j * math.radians(30.0))
TRUE_D = 2.0 + 1.0j

# 世界系控制点（复数平面）
WORLD_PTS = [0j, 1 + 0j, 0 + 1j, 2 + 3j, -1 + 2j, 3 - 1j]


class GeoRef2D:
    """二维相似变换。apply 签名为 (c, d)。"""

    def __init__(self, points):
        self.points = list(points)

    def apply(self, c, d):
        """正变换：世界系 -> 局部系，w = c*z + d。"""
        return [c * z + d for z in self.points]

    def invert(self, c, d, local_points):
        """逆变换：局部系 -> 世界系，z = (w - d)/c。"""
        return [(w - d) / c for w in local_points]


def add_noise(points, sigma, seed):
    """用标准库确定性伪随机源注入噪声，保证可复现。"""
    state = seed

    def next_u():
        nonlocal state
        state = (1103515245 * state + 12345) & 0x7FFFFFFF
        return state / 0x7FFFFFFF

    out = []
    for p in points:
        # Box-Muller 近似（两个均匀源）
        u1 = max(next_u(), 1e-12)
        u2 = next_u()
        r = math.sqrt(-2.0 * math.log(u1))
        theta = 2.0 * math.pi * u2
        out.append(p + sigma * complex(r * math.cos(theta), r * math.sin(theta)))
    return out


def fit_similarity(world, local):
    """Procrustes 闭式解：从对应点估计 c、d。"""
    n = len(world)
    zbar = sum(world) / n
    wbar = sum(local) / n
    num = sum(((z - zbar).conjugate()) * (w - wbar) for z, w in zip(world, local))
    den = sum(abs(z - zbar) ** 2 for z in world)
    c = num / den
    d = wbar - c * zbar
    return c, d


def max_residual(world, local, c, d):
    return max(abs(w - (c * z + d)) for z, w in zip(world, local))


def run_case(label, sigma, seed):
    ref = GeoRef2D(WORLD_PTS)
    clean_local = ref.apply(TRUE_C, TRUE_D)
    observed = add_noise(clean_local, sigma, seed) if sigma > 0 else clean_local

    c_hat, d_hat = fit_similarity(WORLD_PTS, observed)
    recovered = ref.invert(c_hat, d_hat, observed)
    recover_err = max(abs(r - z) for r, z in zip(recovered, WORLD_PTS))
    residual = max_residual(WORLD_PTS, observed, c_hat, d_hat)

    print(f"[{label}] 控制点噪声 sigma = {sigma} m")
    print(f"  真值 c = {TRUE_C.real:.6f}{TRUE_C.imag:+.6f}j, d = {TRUE_D.real:.6f}{TRUE_D.imag:+.6f}j")
    print(f"  恢复 c = {c_hat.real:.6f}{c_hat.imag:+.6f}j, d = {d_hat.real:.6f}{d_hat.imag:+.6f}j")
    print(f"  逆变换恢复世界系最大误差 = {recover_err:.3e} m")
    print(f"  算法残差（最大）           = {residual:.3e} m")
    print(f"  —— 残差与噪声分开报告，未混用 ——")
    return residual, recover_err


def main():
    print("=== VIO 多源融合：坐标对齐最小复现（L0 零依赖）===\n")

    r0, e0 = run_case("无噪声组", 0.0, 0)
    r4, e4 = run_case("4cm 噪声组", 0.04, 42)

    print("\n=== 结论 ===")
    print("无噪声组残差 ≈ 1e-15（机器精度），证明算法本身精确。")
    print("4cm 噪声组残差退化到噪声水平，不可宣称 <5cm 算法精度。")
    print("<5cm 残差成立前提：控制点 RTK 级精度（±1–2cm）。")

    # 断言：把纪律固化成可执行检查
    assert r0 < 1e-12, f"无噪声组算法残差异常：{r0}"
    assert e0 < 1e-12, f"无噪声组参数恢复异常：{e0}"
    assert 0.02 < r4 < 0.10, f"4cm 噪声组残差不在预期区间：{r4}"
    print("\n全部断言通过。")


if __name__ == "__main__":
    main()
