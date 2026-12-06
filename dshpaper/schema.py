"""Zero-ops SQLite schema for the paper_uid flywheel.

One file, no server, no migrations to babysit: ``data/flywheel.db`` holds the
whole chain state for every paper the pipeline has touched.

Tables
------
papers      one row per paper_uid (identity + score + provenance)
evidence    one row per (paper_uid, source_url, content_hash) snapshot
runs        one row per tool execution (idempotency_key + artifact_hash)
gates_log   one row per gate rule check, pass or block
metrics     one row per (period, paper_uid, platform) growth datapoint
costs       one row per run/model token spend (always 0 for local models)
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
    paper_uid TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    venue TEXT,
    slug TEXT,
    paper_dir TEXT,
    source_stage TEXT NOT NULL,
    doi TEXT,
    arxiv_id TEXT,
    score REAL DEFAULT 0,
    score_json TEXT DEFAULT '{}',
    duration_ms INTEGER DEFAULT 0,
    cost_usd REAL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    paper_uid TEXT NOT NULL,
    source_url TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    license_spdx TEXT NOT NULL,
    license_source TEXT,
    http_status INTEGER NOT NULL,
    verified_at TEXT NOT NULL,
    FOREIGN KEY (paper_uid) REFERENCES papers(paper_uid),
    UNIQUE (paper_uid, source_url, content_hash)
);

CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    paper_uid TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    artifact_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    exit_code INTEGER,
    duration_ms INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY (paper_uid) REFERENCES papers(paper_uid)
);

CREATE TABLE IF NOT EXISTS gates_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    paper_uid TEXT NOT NULL,
    gate_name TEXT NOT NULL,
    rule_id TEXT NOT NULL,
    passed INTEGER NOT NULL,
    commercial_allowed INTEGER NOT NULL DEFAULT 1,
    reasons_json TEXT NOT NULL,
    dsh_session_id TEXT,
    checked_at TEXT NOT NULL,
    FOREIGN KEY (paper_uid) REFERENCES papers(paper_uid),
    UNIQUE (paper_uid, gate_name, rule_id, checked_at)
);

CREATE TABLE IF NOT EXISTS metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    paper_uid TEXT NOT NULL,
    platform TEXT NOT NULL,
    impressions INTEGER DEFAULT 0,
    upvotes INTEGER DEFAULT 0,
    stars INTEGER DEFAULT 0,
    downloads INTEGER DEFAULT 0,
    orders INTEGER DEFAULT 0,
    note TEXT,
    FOREIGN KEY (paper_uid) REFERENCES papers(paper_uid),
    UNIQUE (period, paper_uid, platform)
);

CREATE TABLE IF NOT EXISTS costs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    model TEXT NOT NULL,
    tokens_in INTEGER DEFAULT 0,
    tokens_out INTEGER DEFAULT 0,
    cost_usd REAL DEFAULT 0,
    recorded_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES runs(run_id),
    UNIQUE (run_id, model, recorded_at)
);

CREATE INDEX IF NOT EXISTS idx_evidence_paper ON evidence(paper_uid);
CREATE INDEX IF NOT EXISTS idx_runs_paper ON runs(paper_uid);
CREATE INDEX IF NOT EXISTS idx_gates_paper_rule ON gates_log(paper_uid, rule_id);
CREATE INDEX IF NOT EXISTS idx_metrics_paper ON metrics(paper_uid);
"""

TABLES = ("papers", "evidence", "runs", "gates_log", "metrics", "costs")


def init_db(db_path: str | Path) -> dict:
    """Create the schema if absent. Idempotent: safe to call on every run."""
    path = Path(db_path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
        tables = [
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            )
        ]
    finally:
        conn.close()
    return {"status": "ok", "db": str(path), "tables": tables}


def describe(db_path: str | Path) -> dict:
    """Row counts per table, for a quick health check."""
    path = Path(db_path)
    if not path.exists():
        return {"status": "error", "reason": "DB_MISSING", "db": str(path)}
    conn = sqlite3.connect(path)
    try:
        counts = {
            table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in TABLES
        }
    finally:
        conn.close()
    return {"status": "ok", "db": str(path.resolve()), "counts": counts}


def _cli(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        prog="dshpaper init", description="Initialize the paper_uid flywheel database"
    )
    parser.add_argument("--db", default="data/flywheel.db")
    parser.add_argument("--describe", action="store_true", help="only print row counts")
    args = parser.parse_args(argv)
    payload = describe(args.db) if args.describe else init_db(args.db)
    print(json.dumps(payload, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    return _cli(argv)


if __name__ == "__main__":
    raise SystemExit(main())
