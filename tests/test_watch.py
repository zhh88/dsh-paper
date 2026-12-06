"""dshpaper.watch 的离线测试：用本地文件模拟网页变更。"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dshpaper import watch as watcher  # noqa: E402

SAMPLE = ROOT / "tests" / "fixtures" / "page_sample.html"
URL = "https://example.org/changelog.html"


def run_watch(config: Path, state: Path, output: Path, fixture: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "dshpaper.watch",
            "--config", str(config),
            "--state", str(state),
            "--output", str(output),
            "--fixture", str(fixture),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        cwd=str(ROOT),
    )


class WatchPagesTest(unittest.TestCase):
    def test_diff_lines_reports_addition(self):
        additions = watcher.diff_lines("a\nb\n", "a\nb\nc\n")
        self.assertTrue(any("+c" in line for line in additions))

    def test_fingerprint_changes_with_content(self):
        before = watcher.fingerprint({"etag": "", "last_modified": "", "text": "a"})
        after = watcher.fingerprint({"etag": "", "last_modified": "", "text": "b"})
        self.assertNotEqual(before, after)

    def test_offline_three_run_cycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            page = tmp / "page.html"
            page.write_text(SAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
            config = tmp / "config.json"
            fixture = tmp / "fixture.json"
            config.write_text(json.dumps({"pages": [{"name": "fixture page", "url": URL}]}), encoding="utf-8")
            fixture.write_text(json.dumps({URL: str(page)}), encoding="utf-8")
            state = tmp / "state.json"
            output = tmp / "digest.md"

            first = run_watch(config, state, output, fixture)
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertIn("首次 1", first.stdout)
            self.assertIn("首次收录", output.read_text(encoding="utf-8"))

            second = run_watch(config, state, output, fixture)
            self.assertIn("无变化 1", second.stdout)

            changed = SAMPLE.read_text(encoding="utf-8").replace(
                "</body>", "<p>December 5 2026</p><ul><li>New paper with code (SIG)</li></ul></body>"
            )
            page.write_text(changed, encoding="utf-8")
            third = run_watch(config, state, output, fixture)
            self.assertIn("变更 1", third.stdout)
            digest = output.read_text(encoding="utf-8")
            self.assertIn("内容变更", digest)
            self.assertIn("New paper with code", digest)


if __name__ == "__main__":
    unittest.main(verbosity=2)
