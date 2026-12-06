#!/usr/bin/env python3
"""Deterministic paper_uid + SQLite flywheel operations (zero third-party deps).

Commands:
    uid       compute/validate the global paper_uid from a manifest
    capture   fetch raw evidence bytes, save snapshots, fill content_hash
    register  idempotently write papers/evidence/runs/gates_log/metrics/costs
    report    print the full chain state for one paper_uid
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import urllib.error
import urllib.request
from pathlib import Path

from .contract import (
    PAPER_UID_RE,
    canonical_json_bytes,
    sha256_bytes,
    sha256_file,
    utc_now_iso,
)
from .schema import SCHEMA

USER_AGENT = "dsh-paper-flywheel/1.0 (personal research use)"
UID_FIELDS = ("year", "venue", "slug", "title", "doi", "arxiv_id")


def compute_paper_uid(meta: dict) -> str:
    digest_input = {key: str(meta.get(key) or "") for key in UID_FIELDS}
    digest = sha256_bytes(canonical_json_bytes(digest_input)).split(":", 1)[-1][:8]
    return f"{digest_input['year']}-{digest_input['venue']}-{digest_input['slug']}-{digest}"


def load_manifest(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_manifest(path: str | Path, manifest: dict) -> None:
    Path(path).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def evidence_path(evidence_dir: str | Path, index: int) -> Path:
    return Path(evidence_dir) / f"evidence_{index}.bin"


def cmd_uid(args: argparse.Namespace) -> int:
    manifest = load_manifest(args.manifest)
    expected = compute_paper_uid(manifest)
    declared = str(manifest.get("paper_uid") or "")
    ok = declared == expected and bool(PAPER_UID_RE.fullmatch(expected))
    print(
        json.dumps(
            {
                "status": "ok" if ok else "error",
                "paper_uid": expected,
                "declared_paper_uid": declared,
                "valid": ok,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if ok else 2


def cmd_capture(args: argparse.Namespace) -> int:
    manifest = load_manifest(args.manifest)
    out_dir = Path(args.evidence_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    captured: list[dict] = []
    for index, evidence in enumerate(manifest.get("evidence", [])):
        url = str(evidence.get("source_url") or "")
        item: dict = {"index": index, "source_url": url}
        if not url.startswith(("http://", "https://")):
            item.update(status="error", error="INVALID_SOURCE_URL")
            captured.append(item)
            continue
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=args.timeout) as response:
                raw = response.read(args.max_bytes)
                snapshot = evidence_path(out_dir, index)
                snapshot.write_bytes(raw)
                digest = sha256_file(snapshot)
                now = utc_now_iso()
                evidence.update(
                    content_hash=digest,
                    http_status=int(response.status),
                    final_url=response.geturl(),
                    media_type=response.headers.get("Content-Type", "").split(";", 1)[0],
                    etag=response.headers.get("ETag", ""),
                    last_modified=response.headers.get("Last-Modified", ""),
                    fetched_at=now,
                    verified_at=now,
                    evidence_id=digest.split(":", 1)[-1][:16],
                )
                evidence.pop("capture_error", None)
                item.update(status="ok", content_hash=digest, size=len(raw), snapshot=str(snapshot))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "code", None) or str(exc)
            evidence["content_hash"] = ""
            evidence["capture_error"] = f"{type(exc).__name__}: {reason}"
            item.update(status="error", error=evidence["capture_error"])
        captured.append(item)

    save_manifest(args.manifest, manifest)
    print(
        json.dumps(
            {
                "status": "ok" if all(i["status"] == "ok" for i in captured) else "partial",
                "manifest": str(Path(args.manifest).resolve()),
                "evidence_dir": str(out_dir.resolve()),
                "captured": captured,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if all(i["status"] == "ok" for i in captured) else 3


def cmd_register(args: argparse.Namespace) -> int:
    manifest = load_manifest(args.manifest)
    uid = str(manifest.get("paper_uid") or "")
    expected = compute_paper_uid(manifest)
    if uid != expected or not PAPER_UID_RE.fullmatch(uid):
        print(
            json.dumps(
                {"status": "error", "reason": "PAPER_UID_MISMATCH", "expected": expected},
                ensure_ascii=False,
            )
        )
        return 2

    evidence_dir = Path(args.evidence_dir)
    reasons: list[str] = []
    for index, evidence in enumerate(manifest.get("evidence", [])):
        digest = str(evidence.get("content_hash") or "")
        if not digest.startswith("sha256:"):
            reasons.append(f"EVIDENCE_HASH_MISSING[{index}]")
            continue
        snapshot = evidence_path(evidence_dir, index)
        if not snapshot.exists():
            reasons.append(f"EVIDENCE_SNAPSHOT_MISSING[{index}]: {snapshot}")
            continue
        if sha256_file(snapshot) != digest:
            reasons.append(f"EVIDENCE_HASH_MISMATCH[{index}]")
    if reasons:
        print(json.dumps({"status": "blocked", "reasons": reasons}, ensure_ascii=False, indent=2))
        return 4

    db_path = Path(args.db).resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        ensure_schema(conn)
        conn.execute(
            """
            INSERT INTO papers (
                paper_uid, title, venue, slug, paper_dir, source_stage, doi, arxiv_id,
                score, score_json, duration_ms, cost_usd, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(paper_uid) DO UPDATE SET
                title=excluded.title, venue=excluded.venue, slug=excluded.slug,
                paper_dir=excluded.paper_dir, source_stage=excluded.source_stage,
                doi=excluded.doi, arxiv_id=excluded.arxiv_id, score=excluded.score,
                score_json=excluded.score_json, duration_ms=excluded.duration_ms,
                cost_usd=excluded.cost_usd
            """,
            (
                uid,
                manifest["title"],
                manifest.get("venue", ""),
                manifest.get("slug", ""),
                manifest.get("paper_dir", ""),
                manifest.get("source_stage", "unknown"),
                manifest.get("doi", ""),
                manifest.get("arxiv_id", ""),
                float(manifest.get("score", 0)),
                json.dumps(manifest.get("score_json", {}), ensure_ascii=False, sort_keys=True),
                int(manifest.get("duration_ms", 0)),
                float(manifest.get("cost_usd", 0)),
                manifest.get("created_at") or utc_now_iso(),
            ),
        )

        for index, evidence in enumerate(manifest.get("evidence", [])):
            conn.execute(
                """
                INSERT OR IGNORE INTO evidence (
                    paper_uid, source_url, content_hash, license_spdx, license_source,
                    http_status, verified_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uid,
                    evidence["source_url"],
                    evidence["content_hash"],
                    evidence.get("license_spdx", "NOASSERTION"),
                    evidence.get("license_source", ""),
                    int(evidence.get("http_status", 200)),
                    evidence.get("verified_at") or utc_now_iso(),
                ),
            )

        for run in manifest.get("runs", []):
            run_id = str(run.get("run_id") or "")
            if not run_id:
                reasons.append("RUN_ID_MISSING")
                continue
            conn.execute(
                """
                INSERT OR IGNORE INTO runs (
                    run_id, paper_uid, tool_name, tool_version, idempotency_key,
                    artifact_hash, status, exit_code, duration_ms, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    uid,
                    run.get("tool_name", ""),
                    run.get("tool_version", ""),
                    run.get("idempotency_key", ""),
                    run.get("artifact_hash", ""),
                    run.get("status", "ok"),
                    int(run.get("exit_code", 0)),
                    int(run.get("duration_ms", 0)),
                    run.get("created_at") or utc_now_iso(),
                ),
            )
            cost = run.get("cost")
            if cost:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO costs (
                        run_id, model, tokens_in, tokens_out, cost_usd, recorded_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        cost.get("model", "none"),
                        int(cost.get("tokens_in", 0)),
                        int(cost.get("tokens_out", 0)),
                        float(cost.get("cost_usd", 0)),
                        cost.get("recorded_at") or utc_now_iso(),
                    ),
                )

        for gate in manifest.get("gates", []):
            conn.execute(
                """
                INSERT OR IGNORE INTO gates_log (
                    paper_uid, gate_name, rule_id, passed, commercial_allowed,
                    reasons_json, dsh_session_id, checked_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uid,
                    gate.get("gate_name", ""),
                    gate.get("rule_id", ""),
                    int(bool(gate.get("passed", False))),
                    int(bool(gate.get("commercial_allowed", True))),
                    json.dumps(gate.get("reasons", []), ensure_ascii=False),
                    gate.get("dsh_session_id", ""),
                    gate.get("checked_at") or utc_now_iso(),
                ),
            )

        for metric in manifest.get("metrics", []):
            conn.execute(
                """
                INSERT INTO metrics (
                    period, paper_uid, platform, impressions, upvotes, stars,
                    downloads, orders, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(period, paper_uid, platform) DO UPDATE SET
                    impressions=excluded.impressions, upvotes=excluded.upvotes,
                    stars=excluded.stars, downloads=excluded.downloads,
                    orders=excluded.orders, note=excluded.note
                """,
                (
                    metric.get("period", ""),
                    uid,
                    metric.get("platform", ""),
                    int(metric.get("impressions", 0)),
                    int(metric.get("upvotes", 0)),
                    int(metric.get("stars", 0)),
                    int(metric.get("downloads", 0)),
                    int(metric.get("orders", 0)),
                    metric.get("note", ""),
                ),
            )
        conn.commit()
    finally:
        conn.close()

    if reasons:
        print(json.dumps({"status": "partial", "reasons": reasons}, ensure_ascii=False, indent=2))
        return 5

    report = _report(db_path, uid)
    print(
        json.dumps(
            {"status": "ok", "db": str(db_path), "paper_uid": uid, "report": report},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _report(db_path: Path, uid: str) -> dict:
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT paper_uid, title, source_stage, score, duration_ms, cost_usd FROM papers WHERE paper_uid=?",
            (uid,),
        ).fetchone()
        if not row:
            return {"status": "error", "reason": "PAPER_NOT_FOUND"}
        counts = {}
        for table in ("evidence", "runs", "gates_log", "metrics", "costs"):
            column = "run_id" if table == "costs" else "paper_uid"
            if table == "costs":
                counts[table] = conn.execute(
                    "SELECT COUNT(*) FROM costs WHERE run_id IN (SELECT run_id FROM runs WHERE paper_uid=?)",
                    (uid,),
                ).fetchone()[0]
            else:
                counts[table] = conn.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE {column}=?", (uid,)
                ).fetchone()[0]
        gate_stats = conn.execute(
            """
            SELECT gate_name,
                   SUM(CASE WHEN passed=1 THEN 1 ELSE 0 END) AS passed,
                   SUM(CASE WHEN passed=0 THEN 1 ELSE 0 END) AS blocked
            FROM gates_log WHERE paper_uid=? GROUP BY gate_name ORDER BY gate_name
            """,
            (uid,),
        ).fetchall()
        return {
            "paper_uid": row[0],
            "title": row[1],
            "source_stage": row[2],
            "score": row[3],
            "duration_ms": row[4],
            "cost_usd": row[5],
            "counts": counts,
            "gates": [
                {"gate_name": g[0], "passed": g[1], "blocked": g[2]} for g in gate_stats
            ],
        }
    finally:
        conn.close()


def cmd_report(args: argparse.Namespace) -> int:
    db_path = Path(args.db).resolve()
    if not db_path.exists():
        print(json.dumps({"status": "error", "reason": "DB_MISSING"}, ensure_ascii=False))
        return 2
    print(json.dumps(_report(db_path, args.paper_uid), ensure_ascii=False, indent=2))
    return 0


def register(sub) -> None:
    """Attach the flywheel subcommands to an argparse subparser group."""
    uid = sub.add_parser("uid", help="compute/validate paper_uid from a manifest")
    uid.add_argument("--manifest", required=True)
    uid.set_defaults(func=cmd_uid)

    capture = sub.add_parser("capture", help="fetch raw evidence bytes and hashes")
    capture.add_argument("--manifest", required=True)
    capture.add_argument("--evidence-dir", required=True)
    capture.add_argument("--timeout", type=int, default=20)
    capture.add_argument("--max-bytes", type=int, default=500_000)
    capture.set_defaults(func=cmd_capture)

    register_cmd = sub.add_parser("register", help="write flywheel tables from a manifest")
    register_cmd.add_argument("--manifest", required=True)
    register_cmd.add_argument("--evidence-dir", required=True)
    register_cmd.add_argument("--db", default="data/flywheel.db")
    register_cmd.set_defaults(func=cmd_register)

    report = sub.add_parser("report", help="show one paper's flywheel state")
    report.add_argument("--db", default="data/flywheel.db")
    report.add_argument("--paper-uid", required=True)
    report.set_defaults(func=cmd_report)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dshpaper flywheel", description=__doc__)
    register(parser.add_subparsers(dest="command", required=True))
    return parser


def main(argv: list[str] | None = None) -> int:
    from .cli import route

    return route("flywheel", argv)


if __name__ == "__main__":
    raise SystemExit(main())
