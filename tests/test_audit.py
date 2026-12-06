"""The audit must be able to say "no" — and say why.

The failure mode worth guarding against is a provenance check that always passes:
a checker which returns 100% because it never actually looks at the numbers is
worse than no checker, because it manufactures confidence.
"""
import json
import tempfile
import unittest
import zlib
from pathlib import Path

from dshpaper import audit, pdftext


def make_pdf(text: str) -> bytes:
    """A minimal PDF-shaped blob with one FlateDecode stream holding `text`.

    Padded with letters so `looks_textual` sees a page of prose rather than the
    two numbers under test — the same shape a real paper's stream has.
    """
    filler = "lorem ipsum dolor sit amet " * 12
    ops = f"BT /F1 12 Tf 72 720 Td [({text})]TJ [({filler})]TJ ET".encode("latin-1")
    stream = zlib.compress(ops)
    head = (
        b"%PDF-1.4\n1 0 obj\n<< /Length " + str(len(stream)).encode()
        + b" /Filter /FlateDecode >>\nstream\n"
    )
    return head + stream + b"\nendstream\nendobj\ntrailer\n%%EOF\n"


class TestPdfText(unittest.TestCase):
    def test_extracts_number_from_inflated_stream(self):
        text = pdftext.extract_text(make_pdf("PSNR 20.360 and SSIM 0.721"))
        self.assertTrue(pdftext.has_number(text, "20.360"))
        self.assertTrue(pdftext.has_number(text, "0.721"))

    def test_rejoins_kerning_split_fragments(self):
        raw = b"BT [(Captur)8(es)]TJ ET"
        self.assertIn("Captures", pdftext.join_kerning(raw).decode("latin-1"))

    def test_missing_number_is_not_matched(self):
        text = pdftext.extract_text(make_pdf("PSNR 20.360"))
        self.assertFalse(pdftext.has_number(text, "18.777"))

    def test_token_boundary_rejects_prefix(self):
        self.assertFalse(pdftext.has_number("value 20.3600.721", "20.360"))

    def test_match_kind_separates_glued_tables(self):
        glued = "row 18.5220.6530.668"
        self.assertEqual(pdftext.match_kind(glued, "18.522"), "embedded")
        self.assertEqual(pdftext.match_kind("row 20.360 0.721", "20.360"), "exact")
        self.assertEqual(pdftext.match_kind(glued, "99.999"), "absent")

    def test_glyph_soup_is_not_called_textual(self):
        self.assertFalse(pdftext.looks_textual("\x01\x02\x03" * 400))


class TestTableSequence(unittest.TestCase):
    """A glued run proves order, not just presence — that is what pins the columns."""

    BODY = (
        "| 方法 | Objaverse HD | Objaverse CD | Toys4K HD |\n"
        "|---|---|---|---|\n"
        "| MeshAnything | 0.327 | 0.128 | 0.264 |\n"
        "| BPT | 0.126 | 0.043 | 0.091 |\n"
    )

    def test_same_order_is_verified(self):
        corpus = "MeshAnything0.3270.1280.264 and BPT0.1260.0430.091"
        rows = audit.sequence_verified(self.BODY, corpus)
        self.assertEqual([label for label, _ in rows], ["MeshAnything", "BPT"])

    def test_swapped_order_is_not_verified(self):
        corpus = "MeshAnything0.1280.327"
        self.assertEqual(audit.sequence_verified(self.BODY, corpus), [])

    def test_only_present_row_is_verified(self):
        rows = audit.sequence_verified(self.BODY, "MeshAnything0.3270.1280.264")
        self.assertEqual([label for label, _ in rows], ["MeshAnything"])


class TestDerivation(unittest.TestCase):
    def test_explains_an_ablation_delta(self):
        source = {"20.360", "18.522"}
        self.assertEqual(audit.find_derivation(source, "1.838"), "20.360 − 18.522 = 1.838")

    def test_invented_number_has_no_explanation(self):
        self.assertIsNone(audit.find_derivation({"20.360", "18.522"}, "4.444"))


class TestAudit(unittest.TestCase):
    def _topic(self, root: Path, body: str, evidence: bytes | None, evidence_name="evidence_0.bin"):
        topic = root / "topic"
        (topic / "tests").mkdir(parents=True)
        (topic / "paper.md").write_text(
            "---\npaper_uid: test-uid\ndiscipline: rendering\n---\n\n" + body,
            encoding="utf-8",
        )
        (topic / "repro_minimal.py").write_text("print('hi')\n", encoding="utf-8")
        (topic / "tests" / "test_core.py").write_text(
            "import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n        self.assertTrue(True)\n",
            encoding="utf-8",
        )
        ev = root / "evidence" / "test-uid"
        ev.mkdir(parents=True)
        if evidence is not None:
            (ev / evidence_name).write_bytes(evidence)
        return topic, ev

    def test_numbers_without_full_text_are_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            topic, ev = self._topic(root, "PSNR 20.360 提升明显。", b"<html>abstract only</html>")
            row = audit.audit(topic, ev)
            self.assertFalse(row["ok"])
            self.assertEqual(row["numbers"]["traceable"], 0)
            self.assertTrue(any(f.startswith("NUMBERS_UNTRACEABLE") for f in row["findings"]))

    def test_full_text_pdf_closes_the_loop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            topic, ev = self._topic(root, "PSNR 20.360 提升明显。", make_pdf("PSNR 20.360"))
            row = audit.audit(topic, ev)
            self.assertTrue(row["ok"], row["findings"])
            self.assertEqual(row["numbers"]["trace_ratio"], 1.0)
            self.assertEqual(row["evidence"]["content_snapshots"], 1)

    def test_derived_number_without_formula_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            body = "基线 20.360，变体 18.522，掉了 1.838 dB。"
            topic, ev = self._topic(root, body, make_pdf("20.360 18.522"))
            row = audit.audit(topic, ev)
            self.assertFalse(row["ok"])
            self.assertTrue(
                any(f.startswith("NUMBERS_DERIVED_UNANNOTATED") for f in row["findings"])
            )

    def test_derived_number_with_formula_passes_with_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            body = "基线 20.360，变体 18.522，掉 1.838 dB（20.360 − 18.522 = 1.838）。"
            topic, ev = self._topic(root, body, make_pdf("20.360 18.522"))
            row = audit.audit(topic, ev)
            self.assertTrue(row["ok"], row["findings"])
            self.assertTrue(any(n.startswith("NUMBERS_DERIVED") for n in row["notes"]))

    def test_placeholder_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            topic, ev = self._topic(root, "【待核实】指标还没写。", make_pdf("20.360"))
            row = audit.audit(topic, ev)
            self.assertTrue(any(f.startswith("PLACEHOLDER") for f in row["findings"]))

    def test_score_saturation_is_reported(self):
        summary = audit.summarize(
            [
                {"ok": True, "declared_score": 8.0, "numbers": {"trace_ratio": 1.0}},
                {"ok": True, "declared_score": 8.0, "numbers": {"trace_ratio": 1.0}},
            ]
        )
        self.assertEqual(summary["score_distinct"], 1)


class TestEffort(unittest.TestCase):
    """Measured and declared effort must never be mixed into one number."""

    def test_declared_range_is_kept_as_a_range(self):
        e = audit.effort_of(
            {"effort": {"human_hours_low": 8, "human_hours_high": 14, "basis": "x"}},
            prose_lines=10, repro_lines=20, test_lines=30,
        )
        self.assertEqual(e["declared"]["hours_low"], 8.0)
        self.assertEqual(e["declared"]["hours_high"], 14.0)
        self.assertEqual(e["measured"]["artifact_lines"], 60)

    def test_missing_effort_is_none_not_zero(self):
        """Zero would read as "this article was free", which is the bug being fixed."""
        e = audit.effort_of({}, prose_lines=1, repro_lines=2, test_lines=3)
        self.assertIsNone(e["declared"])

    def test_high_below_low_is_rejected(self):
        e = audit.effort_of(
            {"effort": {"human_hours_low": 14, "human_hours_high": 8}}, 1, 1, 1
        )
        self.assertIsNone(e["declared"])


class TestEconomics(unittest.TestCase):
    def _row(self, low=8, high=14, price=19):
        return {
            "effort": {"declared": {"hours_low": low, "hours_high": high}},
            "pricing": {"creem": price},
        }

    def test_no_rate_means_no_money(self):
        """Without a rate the tool must refuse to invent a wage."""
        econ = audit.economics(self._row(), hourly_rate=0.0, platform="creem")
        self.assertEqual(econ["status"], "RATE_NOT_GIVEN")
        self.assertNotIn("cost_high", econ)

    def test_cost_uses_the_declared_range(self):
        econ = audit.economics(self._row(), hourly_rate=50.0, platform="creem")
        self.assertEqual(econ["cost_low"], 400.0)
        self.assertEqual(econ["cost_high"], 700.0)

    def test_break_even_uses_the_expensive_end(self):
        econ = audit.economics(self._row(), hourly_rate=50.0, platform="creem")
        self.assertEqual(econ["net_per_unit"], 17.51)
        # 700 / 17.51 = 39.98 -> 40, not 23 (what the cheap end would give)
        self.assertEqual(econ["units_to_break_even"], 40)

    def test_ladder_is_computed_even_without_a_price(self):
        econ = audit.economics(self._row(price=None), hourly_rate=50.0, platform="creem")
        self.assertEqual(econ["status"], "NO_PRICE")
        self.assertEqual(set(econ["ladder"]), {9, 19, 49})
        self.assertGreater(econ["ladder"][9], econ["ladder"][49])

    def test_undeclared_effort_blocks_the_calculation(self):
        econ = audit.economics(
            {"effort": {"declared": None}, "pricing": {"creem": 19}},
            hourly_rate=50.0, platform="creem",
        )
        self.assertEqual(econ["status"], "EFFORT_NOT_DECLARED")


class TestCompute(unittest.TestCase):
    """Token spend is real, tiny, and must never hide inside the labor number."""

    def _manifest(self, rate=10):
        return {
            "effort": {
                "human_hours_low": 8,
                "human_hours_high": 14,
                "hourly_rate": rate,
                "compute": {
                    "tokens_in": 8_000_000,
                    "tokens_out": 1_100_000,
                    "price_in_per_mtok": 0.5,
                    "price_out_per_mtok": 2.0,
                },
            },
            "pricing": {"creem": 19},
        }

    def test_rate_falls_back_to_the_manifest(self):
        row = {"effort": audit.effort_of(self._manifest(), 1, 1, 1), "pricing": {"creem": 19}}
        econ = audit.economics(row, hourly_rate=0.0, platform="creem")
        self.assertEqual(econ["hourly_rate"], 10)
        self.assertEqual(econ["labor_high"], 140.0)

    def test_cli_rate_overrides_the_manifest(self):
        row = {"effort": audit.effort_of(self._manifest(), 1, 1, 1), "pricing": {"creem": 19}}
        econ = audit.economics(row, hourly_rate=50.0, platform="creem")
        self.assertEqual(econ["hourly_rate"], 50)
        self.assertEqual(econ["labor_high"], 700.0)

    def test_token_cost_is_computed_independently_of_labor(self):
        row = {"effort": audit.effort_of(self._manifest(), 1, 1, 1), "pricing": {"creem": 19}}
        econ = audit.economics(row, hourly_rate=10.0, platform="creem")
        # 8.0M * 0.5 + 1.1M * 2.0 = 4.0 + 2.2
        self.assertEqual(econ["token_cost"], 6.2)
        self.assertEqual(econ["cost_high"], 146.2)
        self.assertLess(econ["token_share"], 0.10)

    def test_token_only_when_no_wage_is_known(self):
        row = {
            "effort": audit.effort_of(
                {"effort": {"human_hours_low": 0, "human_hours_high": 0,
                            "compute": {"tokens_in": 1_000_000, "tokens_out": 0,
                                        "price_in_per_mtok": 1.0, "price_out_per_mtok": 0}}},
                1, 1, 1,
            ),
            "pricing": {"creem": 19},
        }
        econ = audit.economics(row, hourly_rate=0.0, platform="creem")
        self.assertEqual(econ["status"], "TOKEN_ONLY")
        self.assertEqual(econ["cost_high"], 1.0)


if __name__ == "__main__":
    unittest.main()
