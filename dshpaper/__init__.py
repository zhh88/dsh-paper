"""dsh-paper — local-first, offline-capable paper→asset pipeline.

Public surface:

    dshpaper.contract   Tool Contract v1 (canonical JSON, dual hash, idempotency)
    dshpaper.gates      four deterministic gates (evidence / SPDX / AST / visual)
    dshpaper.flywheel   paper_uid plus the SQLite flywheel
    dshpaper.verify     run the four gates for one paper and record the result
    dshpaper.check      structural acceptance for one topic directory
    dshpaper.radar      arXiv / HF paper radar (input port)
    dshpaper.watch      first-hand page change watcher (no-RSS sources)
    dshpaper.site       zero-dependency static knowledge site

Everything is standard library only. No third-party runtime dependency,
no cloud API call, no telemetry.
"""

__version__ = "1.0.0"
__all__ = [
    "__version__",
    "check",
    "contract",
    "flywheel",
    "gates",
    "radar",
    "schema",
    "verify",
    "watch",
]
