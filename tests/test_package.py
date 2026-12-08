"""The bundle builder's job is mostly to say no.

A packaging tool that can only succeed is worthless: it would happily ship a
paper PDF, or an article whose numbers cannot be traced. Most tests here assert
a refusal.
"""
import json
import tempfile
import unittest
from pathlib import Path

from dshpaper import package


def make_topic(root: Path, slug: str, *, body: str = "这段正文没有实测数字。",
               manifest: dict | None = None, pdf: bool = False) -> Path:
    topic = root / slug
    (topic / "tests").mkdir(parents=True)
    (topic / "paper.md").write_text(
        f"---\npaper_uid: {slug}\ndiscipline: rendering\n---\n\n# {slug}\n\n{body}\n",
        encoding="utf-8",
    )
    (topic / "repro_minimal.py").write_text("print('ok')\n", encoding="utf-8")
    (topic / "tests" / "test_core.py").write_text(
        "import unittest\n\n\nclass T(unittest.TestCase):\n"
        "    def test_x(self):\n        self.assertTrue(True)\n",
        encoding="utf-8",
    )
    if manifest is not None:
        (topic / "paper-manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
        )
    if pdf:
        (topic / "source.pdf").write_bytes(b"%PDF-1.4\n")
    return topic


GOOD_MANIFEST = {
    "paper_uid": "t1",
    "title": "A Test Paper",
    "venue": "siggraph",
    "year": 2026,
    "pricing": {"creem": 19},
    "effort": {
        "human_hours_low": 1,
        "human_hours_high": 2,
        "hourly_rate": 10,
        "compute": {
            "tokens_in": 100_000,
            "tokens_out": 10_000,
            "price_in_per_mtok": 0.5,
            "price_out_per_mtok": 2.0,
        },
    },
    "demand": {
        "checked_at": "2026-12-08",
        "signals": [{
            "kind": "named_buyer",
            "tier": "purchase",
            "url": "mailto:buyer@example.test",
            "observed": "夹具：具名买家明确表示愿付 $29",
            "observed_at": "2026-12-08",
        }],
        "buyers_confirmed": 1,
    },
}


class TestRefusals(unittest.TestCase):
    def _bundle(self, root: Path, papers: list[str]) -> Path:
        path = root / "bundle.json"
        path.write_text(
            json.dumps({"slug": "kit", "title": "Kit", "papers": papers, "price_usd": 29}),
            encoding="utf-8",
        )
        return path

    def test_paper_without_manifest_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_topic(root / "examples", "a")
            result = package.build(self._bundle(root, ["a"]), root / "dist",
                                   examples=root / "examples")
            self.assertEqual(result["status"], "REFUSED")
            self.assertTrue(any("paper-manifest" in p for p in result["problems"]))

    def test_paper_pdf_is_refused(self):
        """Redistributing the source PDF is the one thing a bundle must never do."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_topic(root / "examples", "a", manifest=GOOD_MANIFEST, pdf=True)
            result = package.build(self._bundle(root, ["a"]), root / "dist",
                                   examples=root / "examples")
            self.assertEqual(result["status"], "REFUSED")
            self.assertTrue(any("不允许打包" in p for p in result["problems"]))

    def test_untraceable_numbers_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_topic(root / "examples", "a", body="PSNR 提升 20.360 dB。",
                       manifest=GOOD_MANIFEST)
            result = package.build(self._bundle(root, ["a"]), root / "dist",
                                   examples=root / "examples")
            self.assertEqual(result["status"], "REFUSED")

    def test_existing_output_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_topic(root / "examples", "a", manifest=GOOD_MANIFEST)
            bundle = self._bundle(root, ["a"])
            first = package.build(bundle, root / "dist", examples=root / "examples")
            self.assertEqual(first["status"], "OK")
            second = package.build(bundle, root / "dist", examples=root / "examples")
            self.assertEqual(second["status"], "REFUSED")
            self.assertEqual(second["reason"], "OUTPUT_EXISTS")


class TestDemandGate(unittest.TestCase):
    """Provenance says whether it's true; gate 0 says whether to sell it."""

    def _build(self, root: Path, manifest: dict, *, allow: tuple[str, ...] = ()) -> dict:
        make_topic(root / "examples", "a", manifest=manifest)
        data = {"slug": "kit", "title": "Kit", "papers": ["a"], "price_usd": 29}
        if allow:
            data["allow_unverified_papers"] = list(allow)
        bundle = root / "bundle.json"
        bundle.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return package.build(bundle, root / "dist", examples=root / "examples")

    def test_no_demand_signal_refuses_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = dict(GOOD_MANIFEST)
            manifest.pop("demand")
            result = self._build(root, manifest)
            self.assertEqual(result["status"], "REFUSED")
            self.assertTrue(any("需求未验证" in p for p in result["problems"]))

    def test_hand_written_status_cannot_bypass_the_gate(self):
        """`status` is computed from signals, never trusted from the manifest."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = dict(GOOD_MANIFEST)
            manifest["demand"] = {"status": "verified", "signals": [], "buyers_confirmed": 0}
            result = self._build(root, manifest)
            self.assertEqual(result["status"], "REFUSED")

    def test_two_pain_signals_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = dict(GOOD_MANIFEST)
            manifest["demand"] = {"signals": [
                {"kind": "issue", "tier": "pain", "url": f"https://example.test/i/{i}",
                 "observed": "买家问如何复现", "observed_at": "2026-12-08"}
                for i in (1, 2)
            ]}
            self.assertEqual(self._build(root, manifest)["status"], "OK")

    def test_attention_is_not_pain(self):
        """Stars are not demand; counting them as pain would defeat the gate."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = dict(GOOD_MANIFEST)
            manifest["demand"] = {"signals": [
                {"kind": "star", "tier": "attention", "url": f"https://example.test/s/{i}",
                 "observed": "有人点星", "observed_at": "2026-12-08"}
                for i in (1, 2)
            ]}
            result = self._build(root, manifest)
            self.assertEqual(result["status"], "REFUSED")

    def test_explicit_allow_warns_in_artifacts(self):
        """Maintaining an old listing is allowed, but never silently."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = dict(GOOD_MANIFEST)
            manifest.pop("demand")
            result = self._build(root, manifest, allow=("a",))
            self.assertEqual(result["status"], "OK")
            self.assertTrue(result["warnings"])
            out = root / "dist" / "kit"
            self.assertIn("需求验证状态：未通过", (out / "README.md").read_text(encoding="utf-8"))
            self.assertIn("需求验证状态：未通过", (out / "listing.md").read_text(encoding="utf-8"))


class TestBuild(unittest.TestCase):
    def _build(self, root: Path) -> dict:
        make_topic(root / "examples", "a", manifest=GOOD_MANIFEST)
        bundle = root / "bundle.json"
        bundle.write_text(
            json.dumps({"slug": "kit", "title": "Kit", "papers": ["a"], "price_usd": 29}),
            encoding="utf-8",
        )
        return package.build(bundle, root / "dist", examples=root / "examples")

    def test_layout_and_checksums(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = self._build(root)
            self.assertEqual(result["status"], "OK", result.get("problems"))
            out = root / "dist" / "kit"
            for rel in ("README.md", "LICENSE.md", "articles/a.md", "evidence/a.json",
                        "audit.json", "CHECKSUMS.txt",
                        "repro/a/repro_minimal.py", "repro/a/tests/test_core.py"):
                self.assertTrue((out / rel).is_file(), rel)
            sums = (out / "CHECKSUMS.txt").read_text(encoding="utf-8")
            self.assertIn("articles/a.md", sums)
            self.assertIn("repro/a/repro_minimal.py", sums)
            self.assertTrue((root / "dist" / f"kit-{package.date.today().isoformat()}.zip").is_file())

    def test_no_source_material_in_the_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._build(root)
            hits = [
                p for p in (root / "dist" / "kit").rglob("*")
                if p.suffix.lower() in package.FORBIDDEN_SUFFIXES
            ]
            self.assertEqual(hits, [])

    def test_economics_use_the_manifest_rate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = self._build(root)
            econ = result["economics"]
            self.assertEqual(econ["hourly_rate"], 10)
            self.assertEqual(econ["cost_low"], 10.07)   # 1 h * $10 + $0.07 tokens
            self.assertEqual(econ["price"], 29)
            self.assertEqual(econ["units_to_break_even"], 1)

    def test_licence_states_the_source_licenses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._build(root)
            text = (root / "dist" / "kit" / "LICENSE.md").read_text(encoding="utf-8")
            self.assertIn("本包里没有别人的东西", text)
            self.assertIn("A Test Paper", text)


class TestStorefront(unittest.TestCase):
    """Gumroad 的买家读英文、看英文页面；Creem 那段不该混进来。"""

    def _listing(self, root: Path, platform: str) -> str:
        make_topic(root / "examples", "a", manifest=GOOD_MANIFEST)
        bundle = root / "bundle.json"
        bundle.write_text(
            json.dumps({"slug": "kit", "title": "Kit", "papers": ["a"], "price_usd": 29}),
            encoding="utf-8",
        )
        package.build(bundle, root / "dist", platform, examples=root / "examples")
        return (root / "dist" / "kit" / "listing.md").read_text(encoding="utf-8")

    def test_gumroad_listing_has_paste_ready_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = self._listing(Path(tmp), "gumroad")
            for field in ("Product name", "Short blurb", "Description",
                          "Refund policy", "License terms", "Tags"):
                self.assertIn(field, text)

    def test_gumroad_listing_discloses_the_article_language(self):
        """付完钱才发现正文是中文，那是退款加差评，不是惊喜。"""
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("Simplified Chinese", self._listing(Path(tmp), "gumroad"))

    def test_creem_listing_stays_chinese_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertNotIn("Product name", self._listing(Path(tmp), "creem"))

    def test_gumroad_listing_quotes_the_real_net(self):
        """$29 在 Gumroad 到手 $23.97，不是 $25.09——通道费也要减。"""
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("23.97", self._listing(Path(tmp), "gumroad"))


class TestCommercialHint(unittest.TestCase):
    """Mislabelling a permissive licence costs the buyer rights they do have."""

    def test_cc_by_allows_commercial_use(self):
        self.assertIn("允许商业", package._commercial_hint({"license_spdx": "CC-BY-4.0"}))

    def test_arxiv_default_blocks_it(self):
        self.assertIn(
            "非商用",
            package._commercial_hint(
                {"license_spdx": "LicenseRef-arXiv-nonexclusive-distrib-1.0"}
            ),
        )

    def test_explicit_false_beats_a_permissive_spdx(self):
        self.assertIn(
            "非商用",
            package._commercial_hint(
                {"commercial_allowed": False, "license_spdx": "CC-BY-4.0"}
            ),
        )

    def test_unknown_licence_asks_for_a_human(self):
        self.assertIn("人工确认", package._commercial_hint({"license_spdx": "WTFPL-9.9"}))


if __name__ == "__main__":
    unittest.main()
