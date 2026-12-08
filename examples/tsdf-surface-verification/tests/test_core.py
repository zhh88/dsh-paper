"""TSDF Surface Verification L0 机制复现的单元测试（纯标准库）。"""

import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from repro_minimal import (  # noqa: E402
    cauchy_schwarz_holds,
    clip,
    crossing_normal,
    crossing_position,
    crossing_retained,
    derivative_1d,
    first_hit_metrics,
    free_margin,
    fuse,
    hit_margin,
    interpolate_derivative,
    projection_margin,
    tsdf_contribution,
    visibility_votes,
)


class TestFusion(unittest.TestCase):
    def test_clip_saturation(self):
        self.assertEqual(clip(5.0, -2.49, 2.49), 2.49)
        self.assertEqual(clip(-5.0, -2.49, 2.49), -2.49)
        self.assertEqual(clip(0.3, -2.49, 2.49), 0.3)

    def test_tsdf_sign_convention(self):
        # 论文式 4：F = z_obs - axial。体素浅于观测表面（自由空间）为正，深处为负
        self.assertGreater(tsdf_contribution(3.0, 2.9, 2.49), 0)
        self.assertLess(tsdf_contribution(3.0, 3.1, 2.49), 0)
        self.assertEqual(tsdf_contribution(3.0, 9.0, 2.49), -2.49)  # 负向截断

    def test_fuse_weighted(self):
        self.assertAlmostEqual(fuse([(1.0, 3.0), (0.0, 1.0)]), 0.75)
        self.assertEqual(fuse([]), 0.0)

    def test_crossing_interpolation(self):
        # F0=-0.2 F1=0.3 → alpha=0.4，网格 0.035 → 0.014 m
        self.assertAlmostEqual(crossing_position(-0.2, 0.3, 0.035), 0.014, places=6)


class TestNormal(unittest.TestCase):
    def test_two_sided_span_is_2v(self):
        self.assertAlmostEqual(derivative_1d(0.0, 0.5, 1.0, 1.0), 0.5)  # (1-0)/2
        self.assertAlmostEqual(derivative_1d(None, 0.5, 1.0, 1.0), 0.5)  # (1-.5)/1

    def test_one_sided_span_is_v(self):
        self.assertAlmostEqual(derivative_1d(0.0, 0.5, None, 1.0), 0.5)

    def test_both_missing_is_none(self):
        self.assertIsNone(derivative_1d(None, 0.5, None, 1.0))

    def test_sign_conflict_falls_back_to_chord(self):
        # chord>0 但 d0<0 → 回退到 chord
        self.assertAlmostEqual(interpolate_derivative(-1.0, 2.0, 0.5, 1.0), 1.0)

    def test_normal_on_affine_plane_is_exact(self):
        # F = x + y - c：主轴 z 用弦，x/y 双侧差分用 2v，归一化法线应为 (1,1,1)/sqrt3
        n = crossing_normal(
            f0=-0.4, f1=0.6, v=1.0, axis=2,
            neighbors0={0: (-1.4, 0.6), 1: (-1.4, 0.6)},
            neighbors1={0: (-0.4, 1.6), 1: (-0.4, 1.6)},
        )
        expected = 1.0 / math.sqrt(3.0)
        for c in n:
            self.assertAlmostEqual(c, expected, places=6)


class TestVotes(unittest.TestCase):
    def test_margins_clamped(self):
        self.assertAlmostEqual(hit_margin(0.02), 0.019 + 0.68 * 0.02)
        self.assertAlmostEqual(hit_margin(1.0), 0.019 + 0.056)  # 上界
        self.assertAlmostEqual(free_margin(0.01), 0.025 + 0.014)  # 下界

    def test_retain_rules(self):
        self.assertTrue(crossing_retained(2, 0))   # 双支持
        self.assertTrue(crossing_retained(1, 0))   # 单支持无冲突
        self.assertFalse(crossing_retained(1, 1))  # 单支持有冲突
        self.assertTrue(crossing_retained(2, 1))   # 2 Ffree <= H
        self.assertFalse(crossing_retained(2, 2))  # 冲突过多

    def test_visibility_counting(self):
        views = [
            {"D": 3.01, "c": 0.90, "sigma": 0.02, "n": 9, "L": 3.00, "S": 0.02},  # hit
            {"D": 3.02, "c": 0.50, "sigma": 0.03, "n": 9, "L": 3.00, "S": 0.03},  # 低置信，不计
            {"D": 3.50, "c": 0.90, "sigma": 0.02, "n": 9, "L": 3.50, "S": 0.02},  # free 违例
        ]
        self.assertEqual(visibility_votes(3.0, views), (1, 1))


class TestMetrics(unittest.TestCase):
    def test_first_hit_metrics(self):
        # 5 条：命中2 / 有限3 / 早到1
        m = first_hit_metrics([3.01, 3.04, None, 2.80, 3.00],
                              [3.00, 3.10, 3.20, 3.00, 2.95])
        self.assertAlmostEqual(m["C"], 4 / 5)
        self.assertAlmostEqual(m["A_tau"], 2 / 5)
        self.assertAlmostEqual(m["P_10"], 1 / 5)

    def test_missing_prediction_counts_in_denominator(self):
        m = first_hit_metrics([None, None], [1.0, 2.0])
        self.assertEqual(m["C"], 0.0)
        self.assertEqual(m["A_tau"], 0.0)


class TestProjection(unittest.TestCase):
    def test_margin_formula(self):
        b = projection_margin(700.0, 0.05, 0.30, 0.10, 1.5)
        expected_bx = 700.0 * 0.05 * math.sqrt(1 + (0.30 / 1.5) ** 2) / (1.5 - 0.05)
        self.assertAlmostEqual(b[0], expected_bx, places=6)

    def test_behind_camera_returns_none(self):
        self.assertIsNone(projection_margin(700.0, 0.05, 0.0, 0.0, 0.04))

    def test_cauchy_schwarz_bound(self):
        self.assertTrue(cauchy_schwarz_holds(0.05, 0, 0, 0.30, 0.10, 1.5, 0.05, 700.0))
        self.assertFalse(cauchy_schwarz_holds(0.20, 0, 0, 0.30, 0.10, 1.5, 0.05, 700.0))


if __name__ == "__main__":
    unittest.main()
