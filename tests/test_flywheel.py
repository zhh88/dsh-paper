from __future__ import annotations

import argparse
import contextlib
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dshpaper import contract, flywheel  # noqa: E402

NEXUS_UID = "2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54"


class FlywheelTests(unittest.TestCase):
    def test_paper_uid_is_deterministic_for_nexus(self) -> None:
        meta = {
            "year": "2026",
            "venue": "siggraph",
            "slug": "nexus-native-mesh-diffusion",
            "title": "Nexus: Native Mesh Generation with Diffusion",
            "doi": "10.1145/3811344",
            "arxiv_id": "2607.13563",
        }
        self.assertEqual(flywheel.compute_paper_uid(meta), NEXUS_UID)
        meta["title"] = "A different title"
        self.assertNotEqual(flywheel.compute_paper_uid(meta), NEXUS_UID)

    def test_register_is_idempotent_for_evidence_and_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            evidence_dir = root / "evidence"
            evidence_dir.mkdir()
            snapshot = evidence_dir / "evidence_0.bin"
            snapshot.write_bytes(b"<html>cached evidence</html>")
            digest = contract.sha256_file(snapshot)
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")

            meta = {
                "year": "2026",
                "venue": "siggraph",
                "slug": "nexus-native-mesh-diffusion",
                "title": "Nexus: Native Mesh Generation with Diffusion",
                "doi": "10.1145/3811344",
                "arxiv_id": "2607.13563",
            }
            uid = flywheel.compute_paper_uid(meta)
            manifest = {
                **meta,
                "paper_uid": uid,
                "source_stage": "proceedings",
                "paper_dir": "examples/nexus-mesh-diffusion",
                "license_spdx": "CC-BY-4.0",
                "score": 8.0,
                "evidence": [
                    {
                        "source_url": "https://arxiv.org/abs/2607.13563",
                        "content_hash": digest,
                        "http_status": 200,
                        "license_spdx": "CC-BY-4.0",
                        "verified_at": now,
                    }
                ],
                "runs": [],
                "gates": [
                    {
                        "gate_name": "gate_1_fact_provenance",
                        "rule_id": "SOURCE_STAGE_AND_EVIDENCE_HASH",
                        "passed": True,
                        "commercial_allowed": True,
                        "reasons": [],
                        "checked_at": now,
                    }
                ],
                "metrics": [
                    {"period": "2026-12", "platform": "x", "note": "baseline"}
                ],
            }
            manifest_path = root / "manifest.json"
            flywheel.save_manifest(manifest_path, manifest)

            args = argparse.Namespace(
                manifest=str(manifest_path),
                evidence_dir=str(evidence_dir),
                db=str(root / "flywheel.db"),
            )
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(flywheel.cmd_register(args), 0)
                self.assertEqual(flywheel.cmd_register(args), 0)

            conn = sqlite3.connect(args.db)
            try:
                counts = {
                    table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    for table in ("papers", "evidence", "gates_log", "metrics")
                }
            finally:
                conn.close()
            self.assertEqual(counts, {"papers": 1, "evidence": 1, "gates_log": 1, "metrics": 1})

    def test_register_blocks_when_evidence_hash_tampered(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            evidence_dir = root / "evidence"
            evidence_dir.mkdir()
            (evidence_dir / "evidence_0.bin").write_bytes(b"original")
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            meta = {
                "year": "2026", "venue": "siggraph", "slug": "test-paper",
                "title": "Test Paper", "doi": "10.1145/0000001", "arxiv_id": "2601.00001",
            }
            manifest = {
                **meta,
                "paper_uid": flywheel.compute_paper_uid(meta),
                "source_stage": "proceedings",
                "evidence": [
                    {
                        "source_url": "https://arxiv.org/abs/2601.00001",
                        "content_hash": "sha256:" + "0" * 64,
                        "http_status": 200,
                        "verified_at": now,
                    }
                ],
            }
            manifest_path = root / "manifest.json"
            flywheel.save_manifest(manifest_path, manifest)
            args = argparse.Namespace(
                manifest=str(manifest_path),
                evidence_dir=str(evidence_dir),
                db=str(root / "flywheel.db"),
            )
            with contextlib.redirect_stdout(io.StringIO()) as output:
                code = flywheel.cmd_register(args)
            self.assertEqual(code, 4)
            self.assertIn("EVIDENCE_HASH_MISMATCH", output.getvalue())


if __name__ == "__main__":
    unittest.main()
