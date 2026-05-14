"""Developer utilities (e.g. run pytest from the installed CLI)."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def cmd_pytest(args: argparse.Namespace) -> int:
    root = Path(__file__).resolve().parents[1]
    cmd = [sys.executable, "-m", "pytest", str(root / "tests"), "-q"] + args.pytest_args
    return subprocess.call(cmd)


def register(sub: argparse._SubParsersAction) -> None:
    p_test = sub.add_parser("pytest", help="Run pytest suite")
    p_test.add_argument("pytest_args", nargs=argparse.REMAINDER, default=[], help="Extra args for pytest")
    p_test.set_defaults(func=cmd_pytest)
