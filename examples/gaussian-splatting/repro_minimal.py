"""L0 零依赖最小复现：3D Gaussian Splatting 的三个核心机制。

纯标准库，直接 python repro_minimal.py 运行。实现：
  1. 各向异性协方差 Σ = R S Sᵀ Rᵀ
  2. 屏幕投影 Σ' = J Σ Jᵀ（雅可比近似）
  3. 可见性感知 alpha 混合 C = Σ T_i α_i c_i

这是机制演示，不是论文 3D CUDA 光栅化的替代。
"""

import math

# --- 通用小矩阵工具（标准库实现，不依赖 numpy） ---
def matmul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(len(B)))
             for j in range(len(B[0]))] for i in range(len(A))]


def transpose(A):
    return [list(r) for r in zip(*A)]


def inv2(M):
    det = M[0][0] * M[1][1] - M[0][1] * M[1][0]
    if abs(det) < 1e-12:
        return [[0.0, 0.0], [0.0, 0.0]]
    return [[M[1][1] / det, -M[0][1] / det],
            [-M[1][0] / det, M[0][0] / det]]


def rot_z(theta):
    c, s = math.cos(theta), math.sin(theta)
    return [[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]]


def covariance(scale, theta):
    """Σ = R S Sᵀ Rᵀ。scale 三个方向不同 => 各向异性。"""
    S = [[scale[0], 0.0, 0.0], [0.0, scale[1], 0.0], [0.0, 0.0, scale[2]]]
    RS = matmul(rot_z(theta), S)
    return matmul(RS, transpose(RS))


class Gaussian:
    def __init__(self, pos, scale, theta, brightness, opacity=0.85, f=40.0):
        self.pos = pos
        self.sigma = covariance(scale, theta)
        self.brightness = brightness
        self.opacity = opacity
        self.f = f

    def project(self):
        x, y, z = self.pos
        f = self.f
        cx, cy = f * x / z, f * y / z
        J = [[f / z, 0.0, -f * x / (z * z)],
             [0.0, f / z, -f * y / (z * z)]]
        sigma2 = matmul(matmul(J, self.sigma), transpose(J))
        return cx, cy, inv2(sigma2)


def render(gaussians, W=48, H=18):
    chars = " .:-=+*#%@"
    lines = []
    for row in range(H):
        out = []
        for col in range(W):
            px, py = col - W / 2, row - H / 2
            hits = []
            for g in gaussians:
                cx, cy, inv = g.project()
                dx, dy = px - cx, py - cy
                q = inv[0][0] * dx * dx + (inv[0][1] + inv[1][0]) * dx * dy + inv[1][1] * dy * dy
                a = g.opacity * math.exp(-0.5 * q)
                if a > 0.01:
                    hits.append((g.pos[2], a, g.brightness))
            hits.sort(key=lambda h: -h[0])  # 远的先画
            T, acc = 1.0, 0.0
            for _, a, c in hits:
                acc += T * a * c
                T *= (1.0 - a)
                if T < 0.01:
                    break
            out.append(chars[min(int(acc * len(chars)), len(chars) - 1)])
        lines.append("".join(out))
    return "\n".join(lines)


def main():
    print("=== 3DGS 核心机制最小复现（L0 零依赖）===\n")

    isotropic = [
        Gaussian((-3.0, 0.0, 6.0), (0.8, 0.8, 0.8), 0.0, 0.9),
        Gaussian((3.0, 0.0, 6.0), (0.8, 0.8, 0.8), 0.0, 0.9),
    ]
    anisotropic = [
        Gaussian((-3.0, 0.0, 6.0), (1.8, 0.25, 0.8), math.radians(60), 0.9),
        Gaussian((3.0, 0.0, 6.0), (1.8, 0.25, 0.8), math.radians(-60), 0.9),
    ]

    print("[图 1] 各向同性高斯（圆）：\n")
    print(render(isotropic))
    print("\n[图 2] 各向异性高斯（拉伸旋转的椭圆）：\n")
    print(render(anisotropic))

    # 断言：把纪律固化成可执行检查
    sig = isotropic[0].sigma
    assert abs(sig[0][1] - sig[1][0]) < 1e-12, "协方差必须对称"
    det = sig[0][0] * sig[1][1] - sig[0][1] * sig[1][0]
    assert det > 0, "协方差必须正定"
    assert render(isotropic) != render(anisotropic), "各向异性应改变渲染结果"
    print("\n全部断言通过。")


if __name__ == "__main__":
    main()
