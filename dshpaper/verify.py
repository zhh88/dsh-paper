#!/usr/bin/env python3
"""Run the four deterministic gates for one paper and record the results.

Zero third-party dependencies. Writes gate results back into the paper manifest
and a standalone JSON report under agent/state/gate_results/.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from .contract import (
    EvidenceItem,
    ToolEnvelope,
    make_idempotency_key,
    make_run_id,
    sha256_file,
    utc_now_iso,
    write_text_lf,
)
from .flywheel import compute_paper_uid, load_manifest, save_manifest
from .gates import (
    gate_fact_and_provenance,
    gate_spdx_license,
    gate_zero_dependency_ast,
    gate_visual_determinism,
)

TOOL_NAME = "paper.verify"
TOOL_VERSION = "1.0"


def gate_entry(gate_name: str, rule_id: str, result, commercial_allowed: bool | None = None) -> dict:
    return {
        "gate_name": gate_name,
        "rule_id": rule_id,
        "passed": bool(result.passed),
        "commercial_allowed": (
            bool(result.commercial_allowed) if commercial_allowed is None else commercial_allowed
        ),
        "reasons": list(result.reasons),
        "checked_at": utc_now_iso(),
    }


def build_envelope(manifest: dict, uid: str, topic_dir: Path) -> ToolEnvelope:
    evidence_items: list[EvidenceItem] = []
    for index, item in enumerate(manifest.get("evidence", [])):
        evidence_items.append(
            EvidenceItem(
                source_url=item["source_url"],
                content_hash=item.get("content_hash", ""),
                fetched_at=item.get("fetched_at", ""),
                media_type=item.get("media_type", "text/html"),
                http_status=int(item.get("http_status", 200)),
                license_spdx=item.get("license_spdx", "NOASSERTION"),
                license_source=item.get("license_source", ""),
                verified_at=item.get("verified_at", ""),
                evidence_id=item.get("evidence_id", ""),
            )
        )
    payload = {
        "source_stage": manifest.get("source_stage", "unknown"),
        "doi": manifest.get("doi", ""),
        "title": manifest.get("title", ""),
        "spdx_license": manifest.get("license_spdx", "NOASSERTION"),
    }
    return ToolEnvelope.build(
        tool_name=TOOL_NAME,
        tool_version=TOOL_VERSION,
        paper_uid=uid,
        status="ok",
        payload=payload,
        inputs={"paper_dir": manifest.get("paper_dir", "")},
        evidence=evidence_items,
        artifact_file=topic_dir / "paper.md",
    )


def run_visual(topic_dir: Path, artifacts_dir: Path) -> None:
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [sys.executable, str(topic_dir / "repro_minimal.py"), "--artifacts", str(artifacts_dir)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"repro_minimal.py failed: {proc.stderr.strip()[:300]}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dshpaper verify", description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--evidence-dir", required=True)
    parser.add_argument("--artifacts-dir", required=True)
    parser.add_argument("--gate-report", required=True)
    parser.add_argument("--register", action="store_true")
    parser.add_argument("--target", choices=["free", "commercial"], default="free",
                        help="发布目标：free=免费科普（默认），commercial=商业打包，"
                             "非商用许可在 commercial 下会被拦下")
    parser.add_argument("--allowed-domains", default="",
                        help="逗号分隔，覆盖内置可信证据源注册表")
    parser.add_argument("--db", default="data/flywheel.db")
    args = parser.parse_args(argv)

    started = time.perf_counter()
    manifest_path = Path(args.manifest).resolve()
    manifest = load_manifest(manifest_path)
    uid = compute_paper_uid(manifest)
    if manifest.get("paper_uid") != uid:
        print(json.dumps({"status": "error", "reason": "PAPER_UID_MISMATCH", "expected": uid}, ensure_ascii=False))
        return 2

    topic_dir = manifest_path.parent
    paper_md = (topic_dir / "paper.md").read_text(encoding="utf-8")
    envelope = build_envelope(manifest, uid, topic_dir)

    g1 = gate_fact_and_provenance(
        envelope.to_dict(),
        paper_md,
        args.evidence_dir,
        expected_artifact_file=topic_dir / "paper.md",
        allowed_domains=(set(d.strip().lower() for d in args.allowed_domains.split(",") if d.strip())
                         or None),
    )
    target_commercial = args.target == "commercial"
    g2_asset = gate_spdx_license(manifest.get("license_spdx", "NOASSERTION"), target_commercial)
    g2_evidence = gate_spdx_license("NOASSERTION", False)
    g3 = gate_zero_dependency_ast(topic_dir / "repro_minimal.py")

    run1 = Path(args.artifacts_dir) / "run1"
    run2 = Path(args.artifacts_dir) / "run2"
    visual_reason: list[str] = []
    try:
        run_visual(topic_dir, run1)
        run_visual(topic_dir, run2)
        g4 = gate_visual_determinism(
            run1 / "figure.svg", run1 / "figure.ppm",
            run2 / "figure.svg", run2 / "figure.ppm",
        )
    except Exception as exc:  # noqa: BLE001
        visual_reason = [f"VISUAL_GATE_SETUP_ERROR: {exc}"]
        g4 = gate_visual_determinism(
            run1 / "figure.svg", run1 / "figure.ppm",
            run2 / "figure.svg", run2 / "figure.ppm",
        )

    gates = [
        gate_entry("gate_1_fact_provenance", "SOURCE_STAGE_AND_EVIDENCE_HASH", g1),
        gate_entry("gate_2_spdx_license", "PUBLICATION_ASSET_SPDX", g2_asset),
        gate_entry("gate_2_spdx_license", "EVIDENCE_PAGE_NOASSERTION", g2_evidence),
        gate_entry("gate_3_zero_dep_ast", "ZERO_DEP_IMPORT_WHITELIST", g3),
        gate_entry("gate_4_visual_determinism", "VISUAL_DUAL_RUN_AND_STD", g4),
    ]
    if visual_reason:
        gates[-1]["reasons"].extend(visual_reason)
        gates[-1]["passed"] = False

    duration_ms = int((time.perf_counter() - started) * 1000)
    idem = make_idempotency_key(TOOL_NAME, TOOL_VERSION, uid, {"paper_dir": manifest.get("paper_dir", "")})
    run = {
        "run_id": make_run_id(uid, idem),
        "tool_name": TOOL_NAME,
        "tool_version": TOOL_VERSION,
        "idempotency_key": idem,
        "artifact_hash": sha256_file(topic_dir / "paper.md"),
        "status": "ok" if all(g["passed"] for g in gates) else "blocked",
        "exit_code": 0 if all(g["passed"] for g in gates) else 4,
        "duration_ms": duration_ms,
        "created_at": utc_now_iso(),
        "cost": {"model": "none", "tokens_in": 0, "tokens_out": 0, "cost_usd": 0, "recorded_at": utc_now_iso()},
    }

    report = {
        "status": run["status"],
        "paper_uid": uid,
        "target": args.target,
        # 只有「会被打进商业包」的资产才决定商业可行性。证据快照是第三方页面留痕，
        # 永不转售（见 NOTICE），因此 EVIDENCE_PAGE_NOASSERTION 不参与商业判定。
        "commercial_allowed": all(
            g["commercial_allowed"] for g in gates
            if g["rule_id"] != "EVIDENCE_PAGE_NOASSERTION"
        ),
        "commercial_blockers": sorted({
            g["rule_id"] for g in gates
            if not g["commercial_allowed"] and g["rule_id"] != "EVIDENCE_PAGE_NOASSERTION"
        }),
        "publishable": all(g["passed"] for g in gates),
        "run_id": run["run_id"],
        "gates": gates,
        "run": run,
        "checked_at": utc_now_iso(),
    }
    report_path = Path(args.gate_report).resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    write_text_lf(report_path, json.dumps(report, ensure_ascii=False, indent=2) + "\n")

    manifest["gates"] = gates
    manifest["runs"] = [run]
    manifest["duration_ms"] = duration_ms
    manifest["cost_usd"] = 0
    manifest["last_verified_at"] = report["checked_at"]
    save_manifest(manifest_path, manifest)

    if args.register:
        from .flywheel import cmd_register

        register_args = argparse.Namespace(
            manifest=str(manifest_path),
            evidence_dir=args.evidence_dir,
            db=args.db,
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return cmd_register(register_args)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if run["status"] == "ok" else 4


if __name__ == "__main__":
    raise SystemExit(main())
