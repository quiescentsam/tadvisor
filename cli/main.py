"""CLI entry: subcommands mirror ``api/`` layout (decide, portfolio) + ``portfolio.workflow`` + dev."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

_root = Path(__file__).resolve().parents[1]
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

from cli.decide import register as register_decide
from cli.dev import register as register_dev
from cli.portfolio import register as register_portfolio
from cli.workflow import register as register_workflow
from cli.prompts import register as register_prompts
from cli.tools_cmd import register as register_tools


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Single-symbol decide (agents) and portfolio YAML utilities",
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    register_decide(sub)
    register_portfolio(sub)
    register_workflow(sub)
    register_tools(sub)
    register_prompts(sub)
    register_dev(sub)
    return p


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    parser = build_parser()
    args = parser.parse_args(argv)
    func = getattr(args, "func", None)
    if func is None:
        parser.print_help()
        return 2
    return int(func(args))


if __name__ == "__main__":
    raise SystemExit(main())
