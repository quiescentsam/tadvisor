"""CLI to list and run ``agents/tools/<id>`` tools independently of agent graphs."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from agents.tools import ToolDisabledError, ToolNotFoundError, list_tools, load_manifest, run_tool


def cmd_list(_args: argparse.Namespace) -> int:
    for m in list_tools():
        flag = "on" if m.enabled else "off"
        desc = m.description.strip() or "(no description)"
        print(f"{m.id}\t[{flag}]\t{desc}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    m = load_manifest(args.tool_id)
    print(f"id:          {m.id}")
    print(f"enabled:     {m.enabled}")
    print(f"description: {m.description}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    payload: dict[str, Any]
    if args.json:
        payload = json.loads(args.json)
        if not isinstance(payload, dict):
            print("error: --json must decode to an object", file=sys.stderr)
            return 2
    else:
        payload = {}
    try:
        out = run_tool(args.tool_id, **payload)
    except ToolNotFoundError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except ToolDisabledError as e:
        print(f"error: {e}", file=sys.stderr)
        return 3
    except Exception as e:  # noqa: BLE001 — surface tool bugs to the operator
        print(f"error: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2, default=str))
    return 0


def register(sub: argparse._SubParsersAction) -> None:
    p_tools = sub.add_parser("tools", help="List or run agent tools under agents/tools/")
    t_sub = p_tools.add_subparsers(dest="tools_cmd", required=True)

    p_list = t_sub.add_parser("list", help="Print all tools and enabled flag")
    p_list.set_defaults(func=cmd_list)

    p_show = t_sub.add_parser("show", help="Print manifest for one tool id")
    p_show.add_argument("tool_id", help="Directory name under agents/tools/")
    p_show.set_defaults(func=cmd_show)

    p_run = t_sub.add_parser("run", help="Invoke agents.tools.<id>.tool.run(**payload)")
    p_run.add_argument("tool_id", help="Directory name under agents/tools/")
    p_run.add_argument(
        "--json",
        dest="json",
        default=None,
        metavar="PAYLOAD",
        help='JSON object of kwargs, e.g. \'{"message":"hello"}\'',
    )
    p_run.set_defaults(func=cmd_run)
