"""Evidence capture must never pretend a truncated file is verified.

The bug this guards: `capture` read at most 500 KB and then hashed whatever it got,
reporting `status: ok`. A 3.9 MB paper PDF would land in the evidence chain as a
500 KB prefix, hash cleanly against itself, and pass gate_1 — while every number
in the article stayed unverifiable.
"""
import argparse
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dshpaper import flywheel


class FakeResponse:
    def __init__(self, body: bytes, status: int = 200, ctype: str = "application/pdf"):
        self._body = body
        self.status = status
        self.headers = {
            "Content-Type": ctype,
            "ETag": '"deadbeef"',
            "Last-Modified": "Mon, 24 Aug 2026 19:27:42 GMT",
        }

    def read(self, n: int = -1) -> bytes:
        return self._body if n in (0, -1) else self._body[:n]

    def geturl(self) -> str:
        return "https://example.org/paper.pdf"

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def opener_returning(body: bytes, ctype: str = "application/pdf"):
    def opener(_request, timeout=None):
        return FakeResponse(body, ctype=ctype)

    return opener


class TestFetch(unittest.TestCase):
    def test_cap_of_zero_means_unlimited(self):
        raw, meta, truncated = flywheel._fetch(
            "https://example.org/x", max_bytes=0, opener=opener_returning(b"A" * 1000)
        )
        self.assertEqual(len(raw), 1000)
        self.assertFalse(truncated)
        self.assertEqual(meta["media_type"], "application/pdf")

    def test_over_cap_is_flagged_not_silently_cut(self):
        raw, _meta, truncated = flywheel._fetch(
            "https://example.org/x", max_bytes=100, opener=opener_returning(b"A" * 1000)
        )
        self.assertTrue(truncated)
        self.assertEqual(len(raw), 100)

    def test_exactly_at_cap_is_not_truncated(self):
        _raw, _meta, truncated = flywheel._fetch(
            "https://example.org/x", max_bytes=100, opener=opener_returning(b"A" * 100)
        )
        self.assertFalse(truncated)


class TestAppend(unittest.TestCase):
    def _manifest(self, root: Path) -> Path:
        path = root / "paper-manifest.json"
        path.write_text(
            json.dumps({"paper_uid": "2026-x", "evidence": []}, ensure_ascii=False),
            encoding="utf-8",
        )
        return path

    def _args(self, manifest: Path, ev_dir: Path, url: str) -> argparse.Namespace:
        return argparse.Namespace(
            manifest=str(manifest),
            evidence_dir=str(ev_dir),
            url=url,
            media_type="",
            license="CC-BY-4.0",
            license_source="arXiv abstract page",
            timeout=1,
        )

    def test_append_writes_snapshot_and_prefixed_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = self._manifest(root)
            ev_dir = root / "evidence"
            body = b"%PDF-1.4 fake full text 20.360 %%EOF"
            with mock.patch.object(
                flywheel, "_fetch", return_value=(body, {"http_status": 200,
                "final_url": "https://example.org/paper.pdf", "media_type": "application/pdf",
                "etag": '"deadbeef"', "last_modified": "Mon"}, False)
            ):
                code = flywheel.cmd_append(self._args(manifest, ev_dir, "https://example.org/paper.pdf"))
            self.assertEqual(code, 0)
            data = json.loads(manifest.read_text(encoding="utf-8"))
            entry = data["evidence"][0]
            self.assertTrue(entry["content_hash"].startswith("sha256:"))
            self.assertEqual(entry["evidence_id"], entry["content_hash"].split(":")[1][:16])
            self.assertEqual((ev_dir / "evidence_0.bin").read_bytes(), body)

    def test_append_keeps_index_order_for_gate_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = self._manifest(root)
            ev_dir = root / "evidence"
            with mock.patch.object(
                flywheel, "_fetch", return_value=(b"one", {"http_status": 200,
                "final_url": "u1", "media_type": "text/html", "etag": "", "last_modified": ""}, False)
            ):
                flywheel.cmd_append(self._args(manifest, ev_dir, "https://example.org/1"))
                flywheel.cmd_append(self._args(manifest, ev_dir, "https://example.org/2"))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual([e["source_url"] for e in data["evidence"]],
                             ["https://example.org/1", "https://example.org/2"])
            self.assertEqual((ev_dir / "evidence_1.bin").read_bytes(), b"one")

    def test_append_refuses_duplicate_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = self._manifest(root)
            ev_dir = root / "evidence"
            with mock.patch.object(
                flywheel, "_fetch", return_value=(b"x", {"http_status": 200, "final_url": "u",
                "media_type": "text/html", "etag": "", "last_modified": ""}, False)
            ):
                flywheel.cmd_append(self._args(manifest, ev_dir, "https://example.org/1"))
                code = flywheel.cmd_append(self._args(manifest, ev_dir, "https://example.org/1"))
            self.assertEqual(code, 2)
            self.assertEqual(len(json.loads(manifest.read_text(encoding="utf-8"))["evidence"]), 1)


class TestCaptureTruncation(unittest.TestCase):
    def test_truncated_capture_reports_error_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / "m.json"
            manifest.write_text(json.dumps({"evidence": [
                {"source_url": "https://example.org/big.pdf"}
            ]}), encoding="utf-8")
            ev_dir = root / "evidence"
            args = argparse.Namespace(
                manifest=str(manifest), evidence_dir=str(ev_dir), timeout=1, max_bytes=100
            )
            with mock.patch.object(flywheel, "_fetch", return_value=(b"A" * 100, {}, True)):
                code = flywheel.cmd_capture(args)
            self.assertEqual(code, 3)
            self.assertFalse((ev_dir / "evidence_0.bin").exists())
            saved = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual(saved["evidence"][0]["content_hash"], "")
            self.assertIn("TRUNCATED", saved["evidence"][0]["capture_error"])


if __name__ == "__main__":
    unittest.main()
