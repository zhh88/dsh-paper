"""Tests for the rubric engine, the scaffolder and the listing generator."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from dshpaper import distribute, rubric, scaffold

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


class TestRubric(unittest.TestCase):
    def test_rule_counts_per_discipline(self):
        """The three shipped examples must keep their historical counts."""
        expected = {"vio-fusion": 23, "sparse-to-complete": 24, "nexus-mesh-diffusion": 26}
        for slug, count in expected.items():
            rep = rubric.evaluate(EXAMPLES / slug)
            self.assertEqual(len(rep.results), count, f"{slug} 规则数变了")
            self.assertTrue(rep.ok, f"{slug} 不该有失败项：{[(r.rule_id, r.message) for r in rep.failed]}")

    def test_aliases_collapse(self):
        cfg = rubric.load_rubric()
        self.assertEqual(cfg["aliases"]["estimation"], "registration")
        self.assertEqual(cfg["aliases"]["reconstruction"], "rendering")

    def test_unknown_discipline_falls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "t"
            d.mkdir()
            (d / "paper.md").write_text("---\ndiscipline: astrobiology\n---\n", encoding="utf-8")
            canonical, raw = rubric.detect_discipline(d, rubric.load_rubric())
            self.assertEqual(raw, "astrobiology")
            self.assertEqual(canonical, rubric.load_rubric()["default_discipline"])

    def test_missing_files_do_not_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            rep = rubric.evaluate(tmp)
            self.assertFalse(rep.ok)
            self.assertTrue(all(not r.ok for r in rep.failed))


class TestScaffold(unittest.TestCase):
    def test_scaffold_is_never_green(self):
        """A skeleton that passes on its own would be a fake gate."""
        with tempfile.TemporaryDirectory() as tmp:
            dest = scaffold.scaffold("demo", "演示论文", "generic", tmp)
            for name in ("paper.md", "repo-README.md", "distribution-kit.md",
                         "repro_minimal.py", "paper-manifest.json", "tests/test_core.py"):
                self.assertTrue((dest / name).is_file(), name)

            rep = rubric.evaluate(dest)
            ids = {r.rule_id for r in rep.failed}
            self.assertIn("run_repro", ids)
            self.assertIn("unit_tests", ids)
            self.assertFalse(rep.ok)

    def test_manifest_is_portable(self):
        # 路径必须与平台无关：Windows 的反斜杠曾让这条断言假通过
        self.assertEqual(scaffold.repo_relative(ROOT / "examples" / "demo2"), "examples/demo2")
        with tempfile.TemporaryDirectory() as tmp:
            dest = scaffold.scaffold("demo2", "演示论文 2", "rendering", tmp)
            m = json.loads((dest / "paper-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m["status"], "scaffold")
            self.assertNotIn("\\", m["paper_dir"], "paper_dir 必须是 posix 分隔符")

    def test_unknown_discipline_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(scaffold.run("x", "t", "no-such", tmp), 2)


class TestDistribute(unittest.TestCase):
    def test_payout_fee_is_amortized(self):
        one = distribute.take_home(12, "creem", batch=1)
        many = distribute.take_home(12, "creem", batch=100)
        self.assertLess(many["net"], 12)
        self.assertGreater(many["net"], one["net"], "批量提现应当摊薄固定费用")
        self.assertAlmostEqual(one["payout_fee_estimate"], 7.0, places=2)

    def test_gumroad_paypal_is_proportional(self):
        m = distribute.take_home(100, "gumroad", batch=50)
        self.assertAlmostEqual(m["payout_fee_estimate"],
                               round(m["after_fees"] * 0.02, 2), places=2)

    def test_gumroad_counts_the_payment_rail(self):
        """10% + 50¢ 之外还有 2.9% + 30¢。只报前者会让 $29 少算 $1.14。"""
        m = distribute.take_home(29, "gumroad")
        self.assertAlmostEqual(m["platform_fee"], 3.40, places=2)
        self.assertAlmostEqual(m["processor_fee"], 1.14, places=2)
        self.assertAlmostEqual(m["fees_total"], 4.54, places=2)
        self.assertAlmostEqual(m["net"], 23.97, places=2)

    def test_creem_has_no_separate_rail(self):
        """Creem 的 3.9% 已含通道，再减一次就是重复计费。"""
        self.assertEqual(distribute.take_home(29, "creem")["processor_fee"], 0.0)

    def test_gumroad_is_dearer_than_creem_at_same_price(self):
        self.assertLess(distribute.take_home(29, "gumroad")["net"],
                        distribute.take_home(29, "creem")["net"])

    def test_noncommercial_license_blocks_listing(self):
        with tempfile.TemporaryDirectory() as tmp:
            man = Path(tmp) / "m.json"
            man.write_text(json.dumps({"title": "t", "slug": "s", "license_spdx": "CC-BY-NC-SA-4.0",
                                       "paper_dir": str(EXAMPLES / "nexus-mesh-diffusion")}),
                           encoding="utf-8")
            self.assertEqual(distribute.run(str(man), "creem", 12.0, str(Path(tmp) / "out")), 3)

    def test_listing_written(self):
        src = EXAMPLES / "nexus-mesh-diffusion" / "paper-manifest.json"
        with tempfile.TemporaryDirectory() as tmp:
            code = distribute.run(str(src), "creem", 12.0, tmp)
            self.assertEqual(code, 0)
            listing = next(Path(tmp).rglob("listing.md"))
            text = listing.read_text(encoding="utf-8")
            self.assertIn("paper_uid", text)
            self.assertIn("10.78", text)


if __name__ == "__main__":
    unittest.main()
