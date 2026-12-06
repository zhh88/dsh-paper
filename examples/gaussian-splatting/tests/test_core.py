"""L0 核心不变量测试（unittest 标准库，pytest 亦可发现）。"""

import unittest

from repro_minimal import Gaussian, covariance, inv2, matmul, render, transpose


class TestGaussianSplatting(unittest.TestCase):
    def test_covariance_symmetric(self):
        sig = covariance((1.8, 0.25, 0.8), 0.7)
        self.assertAlmostEqual(sig[0][1], sig[1][0], places=12)
        self.assertAlmostEqual(sig[0][2], sig[2][0], places=12)
        self.assertAlmostEqual(sig[1][2], sig[2][1], places=12)

    def test_covariance_positive_definite(self):
        sig = covariance((1.8, 0.25, 0.8), 0.7)
        det = (sig[0][0] * (sig[1][1] * sig[2][2] - sig[1][2] * sig[2][1])
               - sig[0][1] * (sig[1][0] * sig[2][2] - sig[1][2] * sig[2][0])
               + sig[0][2] * (sig[1][0] * sig[2][1] - sig[1][1] * sig[2][0]))
        self.assertGreater(det, 0.0)

    def test_anisotropy_changes_render(self):
        iso = [Gaussian((0.0, 0.0, 6.0), (0.8, 0.8, 0.8), 0.0, 0.9)]
        ani = [Gaussian((0.0, 0.0, 6.0), (1.8, 0.25, 0.8), 0.7, 0.9)]
        self.assertNotEqual(render(iso), render(ani))

    def test_inverse_2x2(self):
        M = [[4.0, 1.0], [2.0, 3.0]]
        I = matmul(M, inv2(M))
        self.assertAlmostEqual(I[0][0], 1.0, places=10)
        self.assertAlmostEqual(I[1][1], 1.0, places=10)
        self.assertAlmostEqual(I[0][1], 0.0, places=10)


if __name__ == "__main__":
    unittest.main()
