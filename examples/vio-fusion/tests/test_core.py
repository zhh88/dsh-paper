"""L0 核心不变量测试（unittest 标准库，pytest 亦可发现）。"""

import cmath
import math
import unittest

from repro_minimal import (
    TRUE_C,
    TRUE_D,
    WORLD_PTS,
    GeoRef2D,
    add_noise,
    fit_similarity,
    max_residual,
)


class TestSimilarity(unittest.TestCase):
    def test_apply_signature(self):
        """apply 必须接受 (c, d) 两个参数。"""
        ref = GeoRef2D([1 + 0j])
        out = ref.apply(TRUE_C, TRUE_D)
        self.assertAlmostEqual(out[0], TRUE_C * (1 + 0j) + TRUE_D)

    def test_invert_roundtrip(self):
        ref = GeoRef2D(WORLD_PTS)
        local = ref.apply(TRUE_C, TRUE_D)
        back = ref.invert(TRUE_C, TRUE_D, local)
        for z, b in zip(WORLD_PTS, back):
            self.assertAlmostEqual(abs(z - b), 0.0, places=12)

    def test_fit_no_noise(self):
        ref = GeoRef2D(WORLD_PTS)
        local = ref.apply(TRUE_C, TRUE_D)
        c, d = fit_similarity(WORLD_PTS, local)
        self.assertLess(abs(c - TRUE_C), 1e-12)
        self.assertLess(abs(d - TRUE_D), 1e-12)

    def test_residual_vs_noise(self):
        ref = GeoRef2D(WORLD_PTS)
        clean = ref.apply(TRUE_C, TRUE_D)
        noisy = add_noise(clean, 0.04, 42)
        c, d = fit_similarity(WORLD_PTS, noisy)
        residual = max_residual(WORLD_PTS, noisy, c, d)
        self.assertGreater(residual, 0.02)
        self.assertLess(residual, 0.10)


if __name__ == "__main__":
    unittest.main()
