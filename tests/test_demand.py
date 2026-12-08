"""Gate 0: demand evidence must be shaped, sourced and computed — not declared."""
import json
import tempfile
import unittest
from pathlib import Path

from dshpaper import demand


def write_topic(root: Path, manifest: dict | None) -> Path:
    topic = root / "a"
    topic.mkdir(parents=True, exist_ok=True)
    if manifest is not None:
        (topic / "paper-manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
        )
    return topic


def signal(tier: str, n: int = 1, **over) -> dict:
    out = {
        "kind": "issue", "tier": tier, "url": f"https://example.test/{n}",
        "observed": "有人明确表示卡在这里", "observed_at": "2026-12-08",
    }
    out.update(over)
    return out


class TestDemand(unittest.TestCase):
    def test_no_manifest_is_a_fact_not_a_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = demand.evaluate(write_topic(Path(tmp), None))
            self.assertEqual(r["status"], "NO_MANIFEST")
            self.assertEqual(len(demand.gate_reasons(r)), 1)

    def test_empty_signals_are_unverified(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = demand.evaluate(write_topic(Path(tmp), {"demand": {"signals": []}}))
            self.assertEqual(r["status"], "UNVERIFIED")
            self.assertIn("需求未验证", demand.gate_reasons(r)[0])

    def test_written_status_cannot_bypass(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = demand.evaluate(write_topic(Path(tmp), {
                "demand": {"status": "verified", "signals": []}
            }))
            self.assertEqual(r["status"], "UNVERIFIED")

    def test_one_purchase_signal_verifies(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = demand.evaluate(write_topic(Path(tmp), {
                "demand": {"signals": [signal("purchase")]}
            }))
            self.assertEqual(r["status"], "VERIFIED")
            self.assertEqual(demand.gate_reasons(r), [])

    def test_two_pain_signals_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = demand.evaluate(write_topic(Path(tmp), {
                "demand": {"signals": [signal("pain", 1), signal("pain", 2)]}
            }))
            self.assertEqual(r["status"], "VERIFIED")

    def test_two_attention_signals_do_not(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = demand.evaluate(write_topic(Path(tmp), {
                "demand": {"signals": [signal("attention", 1), signal("attention", 2)]}
            }))
            self.assertEqual(r["status"], "UNVERIFIED")

    def test_signal_without_url_does_not_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = demand.evaluate(write_topic(Path(tmp), {
                "demand": {"signals": [signal("purchase", url="")]}
            }))
            self.assertEqual(r["status"], "UNVERIFIED")
            self.assertTrue(any("缺字段" in p for p in r["problems"]))

    def test_unknown_tier_does_not_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = demand.evaluate(write_topic(Path(tmp), {
                "demand": {"signals": [signal("vibes")]}
            }))
            self.assertEqual(r["status"], "UNVERIFIED")
            self.assertTrue(any("tier 非法" in p for p in r["problems"]))

    def test_report_itself_is_not_a_pass_fail_gate(self):
        """UNVERIFIED is a state, not a crash — the report must stay readable."""
        with tempfile.TemporaryDirectory() as tmp:
            topic = write_topic(Path(tmp), {"demand": {"signals": []}})
            self.assertEqual(demand.main(["--topic", str(topic)]), 0)


if __name__ == "__main__":
    unittest.main()
