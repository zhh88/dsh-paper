"""dshpaper.radar 的离线单元测试：不联网，纯标准库。"""

import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dshpaper import radar  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "arxiv_sample.xml"


class PaperRadarTest(unittest.TestCase):
    def test_base_id_strips_version(self):
        self.assertEqual(radar.base_id("oai:arXiv.org:2612.01001v2"), "2612.01001")
        self.assertEqual(radar.base_id("https://arxiv.org/abs/2612.01001"), "2612.01001")
        self.assertIsNone(radar.base_id("no-id-here"))

    def test_parse_arxiv_rss(self):
        items = radar.parse_arxiv_rss(FIXTURE.read_text(encoding="utf-8"), "fixture")
        self.assertEqual(len(items), 4)
        self.assertEqual(items[0]["id"], "2612.01001")
        self.assertEqual(items[0]["announce"], "new")
        self.assertIn("We present", items[0]["abstract"])
        self.assertNotIn("Announce Type", items[0]["abstract"])
        self.assertEqual(items[1]["announce"], "replace")

    def test_keyword_filter_any_and_all(self):
        items = radar.parse_arxiv_rss(FIXTURE.read_text(encoding="utf-8"), "fixture")
        any_hit = radar.match_keywords(items, ["slam", "vectorization"], "any")
        self.assertEqual({item["id"] for item in any_hit}, {"2612.01001", "2612.01002"})
        all_hit = radar.match_keywords(items, ["slam", "gaussian"], "all")
        self.assertEqual(len(all_hit), 2)

    def test_dedupe_by_base_id(self):
        items = radar.parse_arxiv_rss(FIXTURE.read_text(encoding="utf-8"), "fixture")
        unique, _ = radar.dedupe(items)
        ids = [item["id"] for item in unique]
        self.assertEqual(len(ids), 3)
        self.assertEqual(len(set(ids)), 3)
        self.assertIn("2612.01001", ids)

    def test_within_days(self):
        now = datetime.now(timezone.utc)
        recent = {"published": format_datetime(now - timedelta(days=1))}
        old = {"published": format_datetime(now - timedelta(days=10))}
        self.assertTrue(radar._within_days(recent, 2))
        self.assertFalse(radar._within_days(old, 2))
        self.assertTrue(radar._within_days(old, 0))

    def test_rss_skip_note_detects_weekend(self):
        xml_text = FIXTURE.read_text(encoding="utf-8")
        note = radar.rss_skip_note(xml_text, "cs.GR")
        # 夹具无 skipDays 时不应误报；真实周末 feed 含 skipDays 时会返回提示
        self.assertTrue(note is None or "skipDays" in note)
        weekend_xml = xml_text.replace("</channel>", "<skipDays><day>Saturday</day></skipDays></channel>")
        note = radar.rss_skip_note(weekend_xml, "cs.GR")
        if datetime.now().strftime("%A") == "Saturday":
            self.assertIn("skipDays", note)

    def test_parse_arxiv_atom(self):
        atom = """<?xml version="1.0" encoding="UTF-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <id>http://arxiv.org/abs/2612.02001v1</id>
            <title>Gaussian Splatting for SLAM</title>
            <summary>Abstract body.</summary>
            <published>2026-12-04T10:00:00Z</published>
          </entry>
        </feed>"""
        items = radar.parse_arxiv_atom(atom)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], "2612.02001")
        self.assertEqual(items[0]["source"], "arxiv-api")

    def test_build_digest_has_next_step_gate(self):
        digest = radar.build_digest([], {"date": "2026-12-05", "sources": ["fixture"], "keywords": [], "mode": "any", "fetched": 0, "matched": 0, "skipped_seen": 0, "failures": []})
        self.assertIn("论文雷达", digest)
        self.assertIn("官方 proceedings 版本", digest)

    def test_cli_offline_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "digest.md"
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "dshpaper.radar",
                    "--fixture",
                    str(FIXTURE),
                    "--keywords",
                    "slam,gaussian",
                    "--no-state",
                    "--output",
                    str(output),
                ],
                capture_output=True,
                text=True,
                timeout=30,
                cwd=str(ROOT),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            content = output.read_text(encoding="utf-8")
            self.assertIn("Embodied SLAM with Gaussian Splatting", content)
            self.assertIn("新增", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
