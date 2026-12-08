"""Unified command line entry point for dsh-paper.

Every subcommand is a thin shell over a module in this package, so the same
logic is reachable as ``dshpaper ...``, ``python -m dshpaper ...``, and
``python -m dshpaper.<module> ...``.

    dshpaper init                 create data/flywheel.db
    dshpaper new --slug X         scaffold a topic from templates/rubric.json
    dshpaper check --topic DIR    structural acceptance for one topic
    dshpaper agent run --topic D  local repair loop against Ollama
    dshpaper distribute           generate Creem / Gumroad listing material
    dshpaper radar                pull today's candidate papers into inbox/
    dshpaper watch                diff first-hand pages that have no RSS
    dshpaper check --topic DIR    structural acceptance for one topic
    dshpaper verify --manifest M  run the four deterministic gates
    dshpaper flywheel report      inspect the paper_uid chain
    dshpaper site build           render site/public/

Commands that own their option set (verify / check / radar / watch / site *)
are dispatched straight to their module ``main``, so there is exactly one
place where each argument list is defined.
"""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__, agent, audit, check, demand, distribute, flywheel, package, radar, rubric, scaffold, schema, verify, watch
from .site import build as site_build
from .site import import_paper, make_dark_svg, verify_site

BANNER = "dsh-paper — local-first paper→asset pipeline (stdlib only, no cloud API)"

#: top-level command -> module entry point
DELEGATED = {
    "verify": verify.main,
    "check": check.main,
    "radar": radar.main,
    "watch": watch.main,
    "new": scaffold.main,
    "rubric": rubric.main,
    "agent": agent.main,
    "distribute": distribute.main,
    "audit": audit.main,
    "package": package.main,
    "demand": demand.main,
}

#: ``dshpaper site <action>`` -> module entry point
SITE_DELEGATED = {
    "build": site_build.main,
    "verify": verify_site.main,
    "import": import_paper.main,
    "dark-svg": make_dark_svg.main,
}


def _cmd_init(args: argparse.Namespace) -> int:
    payload = schema.describe(args.db) if args.describe else schema.init_db(args.db)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if payload.get("status") == "ok" else 2


def _cmd_help_fallback(name: str):
    def action(_args: argparse.Namespace) -> int:
        print(f"'{name}' is dispatched to its own module; run: dshpaper {name} --help")
        return 2

    return action


def _stub(sub, name: str, help_text: str):
    """Register a help-only entry; real parsing lives in the target module."""
    parser = sub.add_parser(name, help=help_text, description=help_text, add_help=True)
    parser.set_defaults(func=_cmd_help_fallback(name))
    return parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dshpaper",
        description=BANNER,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "each subcommand also runs standalone, e.g. python -m dshpaper.verify --help\n"
            "docs: docs/README.md   contract: docs/contract.md   gates: docs/gates.md"
        ),
    )
    parser.add_argument("--version", action="version", version=f"dshpaper {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="<command>")

    init = sub.add_parser("init", help="create the SQLite flywheel schema")
    init.add_argument("--db", default="data/flywheel.db")
    init.add_argument("--describe", action="store_true", help="only print row counts")
    init.set_defaults(func=_cmd_init)

    fw = sub.add_parser("flywheel", help="paper_uid identity and the SQLite flywheel")
    flywheel.register(fw.add_subparsers(dest="subcommand", required=True, metavar="<action>"))

    _stub(sub, "verify", "run the four deterministic gates for one paper")
    _stub(sub, "check", "structural acceptance for one topic directory")
    _stub(sub, "new", "scaffold a new paper topic from templates/rubric.json")
    _stub(sub, "rubric", "evaluate one topic against templates/rubric.json")
    _stub(sub, "agent", "local model repair loop: rubric failures -> draft")
    _stub(sub, "distribute", "generate Creem / Gumroad listing material")
    _stub(sub, "audit", "numeric provenance audit: are the numbers actually in the source?")
    _stub(sub, "package", "build a sellable bundle: articles + repro + evidence receipts")
    _stub(sub, "demand", "gate 0: is there evidence anyone wants this write-up?")
    _stub(sub, "radar", "arXiv / HF paper radar into inbox/")
    _stub(sub, "watch", "diff first-hand pages that have no RSS")

    site = sub.add_parser("site", help="static knowledge site")
    site_sub = site.add_subparsers(dest="subcommand", required=True, metavar="<action>")
    _stub(site_sub, "build", "render site/public/ from Markdown")
    _stub(site_sub, "verify", "acceptance checks for a built site")
    _stub(site_sub, "import", "adapt an example paper into the site")
    _stub(site_sub, "dark-svg", "derive dark variants of SVG figures")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args:
        head = args[0]
        if head in DELEGATED:
            return DELEGATED[head](args[1:])
        if head == "site" and len(args) > 1 and args[1] in SITE_DELEGATED:
            return SITE_DELEGATED[args[1]](args[2:])
    parsed = build_parser().parse_args(args)
    return parsed.func(parsed)


def route(*prefix: str, argv: list[str] | None = None) -> int:
    """Re-enter the CLI with a forced leading group, used by module main()."""
    rest = list(sys.argv[1:] if argv is None else argv)
    return main([*prefix, *rest])


if __name__ == "__main__":
    raise SystemExit(main())
