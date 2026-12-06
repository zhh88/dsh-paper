#!/usr/bin/env python3
"""Sparse-to-Complete 轨迹规划 L0 复现的单元测试（纯标准库）。

锁住的都是「不改就会悄悄错」的性质：
  - 视锥判定的四个边界（前向 / 背后 / 超距 / 出角）
  - 覆盖集合的单调性（加相机不能减少覆盖）
  - 贪心的停止条件（每步增益必须高于阈值）
  - 两条基线的关系（输入 < 输入间插值 < 规划 + 插值）
  - 双跑确定性（图表字节完全一致）
"""

import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from repro_minimal import (  # noqa: E402
    GAIN_PHI,
    ROOM,
    coverage,
    interpolate,
    interpolate_ring,
    link_planned,
    plan_trajectory,
    pose_distance,
    room_surface,
    visible,
    write_artifacts,
)

INPUTS = [
    ((1.0, 1.0, 1.4), math.radians(35), -0.20),
    ((5.0, 1.0, 1.4), math.radians(145), -0.20),
    ((1.0, 3.0, 1.4), math.radians(-35), -0.20),
    ((5.0, 3.0, 1.4), math.radians(215), -0.20),
]


class TestFrustum(unittest.TestCase):
    def test_point_straight_ahead_is_visible(self):
        cam = ((2.0, 2.0, 1.3), 0.0, 0.0)          # 朝 +x
        self.assertTrue(visible(cam, (3.0, 2.0, 1.3)))

    def test_point_behind_is_not_visible(self):
        cam = ((2.0, 2.0, 1.3), 0.0, 0.0)
        self.assertFalse(visible(cam, (1.0, 2.0, 1.3)))

    def test_point_beyond_far_plane_is_not_visible(self):
        cam = ((0.2, 2.0, 1.3), 0.0, 0.0)
        self.assertFalse(visible(cam, (5.9, 2.0, 1.3)), "超出 FAR 不可见")

    def test_point_outside_hfov_is_not_visible(self):
        cam = ((2.0, 2.0, 1.3), 0.0, 0.0)
        # 深度 1 m、横向偏移 2 m → 超出 55°/2 的半张角
        self.assertFalse(visible(cam, (3.0, 4.0, 1.3)))

    def test_surface_points_stay_inside_room(self):
        for x, y, z in room_surface():
            self.assertTrue(0.0 <= x <= ROOM[0] and 0.0 <= y <= ROOM[1]
                            and 0.0 <= z <= ROOM[2])


class TestCoverage(unittest.TestCase):
    def test_coverage_is_monotone(self):
        pts = room_surface()
        seen = coverage(pts, INPUTS)
        grown = coverage(pts, INPUTS + [((3.0, 2.0, 1.5), 0.0, 0.0)])
        self.assertLessEqual(seen, grown, "加相机只能扩大覆盖集")

    def test_inputs_cover_only_a_small_fraction(self):
        pts = room_surface()
        ratio = len(coverage(pts, INPUTS)) / len(pts)
        self.assertLess(ratio, 0.30, "4 张稀疏视角本就不该覆盖大半场景")
        self.assertGreater(ratio, 0.0)


class TestPoseGeometry(unittest.TestCase):
    def test_pose_distance_zero_for_same_pose(self):
        self.assertAlmostEqual(pose_distance(INPUTS[0], INPUTS[0]), 0.0, places=9)

    def test_pose_distance_is_symmetric(self):
        a, b = INPUTS[0], INPUTS[1]
        self.assertAlmostEqual(pose_distance(a, b), pose_distance(b, a), places=9)

    def test_interpolate_returns_requested_count(self):
        mid = interpolate(INPUTS[0], INPUTS[1], 3)
        self.assertEqual(len(mid), 3)
        for pos, yaw, _pitch in mid:
            self.assertTrue(min(0.0, ROOM[0]) <= pos[0] <= max(0.0, ROOM[0]))
            self.assertTrue(-math.pi <= yaw <= 2 * math.pi)


class TestPlanner(unittest.TestCase):
    def test_every_step_beats_threshold(self):
        pts = room_surface()
        _accepted, history = plan_trajectory(pts, INPUTS)
        self.assertTrue(history, "当前设置下应当至少新增一台相机")
        budget = len(pts) * GAIN_PHI
        for _step, _cam, gain, _total in history:
            self.assertGreater(gain, budget, "停止条件必须是增益落到阈值以下")

    def test_total_gain_matches_coverage(self):
        pts = room_surface()
        accepted, history = plan_trajectory(pts, INPUTS)
        base = len(coverage(pts, INPUTS))
        self.assertEqual(history[-1][3] - base if history else 0,
                         sum(h[2] for h in history),
                         "逐步增益之和必须等于覆盖点增量（无重复计数）")
        self.assertEqual(len(coverage(pts, accepted)), history[-1][3] if history else base)

    def test_respects_max_cameras(self):
        pts = room_surface()
        accepted, _history = plan_trajectory(pts, INPUTS, max_cams=2)
        self.assertLessEqual(len(accepted) - len(INPUTS), 2)

    def test_planned_beats_interpolation_between_inputs(self):
        pts = room_surface()
        naive = coverage(pts, interpolate_ring(INPUTS, 2))
        accepted, _ = plan_trajectory(pts, INPUTS)
        planned = coverage(pts, link_planned(accepted, INPUTS, 2))
        self.assertGreater(len(planned), len(naive),
                           "规划必须比只在输入间插值覆盖更多——这是论文第三点主张")
        self.assertGreater(len(naive), len(coverage(pts, INPUTS)),
                           "输入间插值本身也应当比纯输入多一点")


class TestDeterminism(unittest.TestCase):
    def test_two_runs_produce_identical_artifacts(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            sa, pa = write_artifacts(a)
            sb, pb = write_artifacts(b)
            self.assertEqual(sa.read_bytes(), sb.read_bytes(), "SVG 必须双跑一致")
            self.assertEqual(pa.read_bytes(), pb.read_bytes(), "PPM 必须双跑一致")
            head = pa.read_bytes()[:15]
            self.assertTrue(head.startswith(b"P6\n800 600\n255\n"))

    def test_planner_is_deterministic(self):
        pts = room_surface()
        first = [c for _s, c, _g, _t in plan_trajectory(pts, INPUTS)[1]]
        second = [c for _s, c, _g, _t in plan_trajectory(pts, INPUTS)[1]]
        self.assertEqual(first, second, "贪心不得依赖随机顺序")


if __name__ == "__main__":
    unittest.main()
