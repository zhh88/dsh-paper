#!/usr/bin/env python3
"""Nexus L0 机制复现的单元测试（纯标准库）。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from repro_minimal import (  # noqa: E402
    coarse_to_fine,
    euclidean_sq,
    octree_path,
    quantize,
    recover_edges,
    recover_faces,
    spacetime_1st,
    spacetime_2nd,
)


class TestOctree(unittest.TestCase):
    def test_quantize_range(self):
        self.assertEqual(quantize((-1.0, -1.0, -1.0), 9), (0, 0, 0))
        self.assertEqual(quantize((1.0, 1.0, 1.0), 9), (511, 511, 511))
        self.assertEqual(quantize((0.0, 0.0, 0.0), 4), (8, 8, 8))

    def test_octree_path_length_and_range(self):
        path = octree_path((8, 8, 8), 4)
        self.assertEqual(len(path), 4)
        self.assertTrue(all(0 <= o <= 7 for o in path))

    def test_coarse_to_fine_monotonic(self):
        tree = coarse_to_fine([(0.0, 0.0, 0.0), (0.8, 0.1, 0.2)], 5)
        counts = tree["per_level"]
        self.assertEqual(len(counts), 5)
        self.assertTrue(all(b >= a for a, b in zip(counts, counts[1:])))


class TestSpacetimeInterval(unittest.TestCase):
    def setUp(self):
        self.emb = {
            "u": (0.0, 0.0, 0.0, 0.0),
            "v": (0.6, 0.0, 0.0, 0.0),
            "w": (0.1, 0.0, 0.8, 0.8),
        }

    def test_nearer_in_space_can_be_no_edge(self):
        d_uv = spacetime_1st(self.emb["u"], self.emb["v"], 2)
        d_uw = spacetime_1st(self.emb["u"], self.emb["w"], 2)
        spatial_uv = euclidean_sq(self.emb["u"][:2], self.emb["v"][:2])
        spatial_uw = euclidean_sq(self.emb["u"][:2], self.emb["w"][:2])
        self.assertGreater(d_uv, 0)
        self.assertLess(d_uw, 0)
        self.assertLess(spatial_uw, spatial_uv)

    def test_recover_edges_excludes_time_like_pair(self):
        edges = recover_edges(self.emb, spatial_dim=2)
        self.assertEqual(edges, [("u", "v")])

    def test_second_order_sign(self):
        e = {
            "0": (0.0, 0.0, 0.0, 0.0),
            "1": (1.0, 0.0, 0.1, 0.0),
            "2": (0.0, 1.0, 0.0, 0.1),
        }
        self.assertGreater(spacetime_2nd(e["0"], e["1"], e["2"], 2), 0)


class TestFaceRecovery(unittest.TestCase):
    def test_k4_yields_six_edges_four_faces(self):
        emb = {
            "0": (0.0, 0.0, 0.0, 0.0),
            "1": (1.0, 0.0, 0.1, 0.0),
            "2": (0.0, 1.0, 0.0, 0.1),
            "3": (1.0, 1.0, 0.1, 0.1),
            "x": (0.1, 0.1, 3.0, 3.0),
        }
        edges = recover_edges(emb, spatial_dim=2)
        faces = recover_faces(emb, edges, spatial_dim=2)
        self.assertEqual(len(edges), 6)
        self.assertEqual(len(faces), 4)
        self.assertTrue(all("x" not in f for f in faces))


if __name__ == "__main__":
    unittest.main(verbosity=2)
