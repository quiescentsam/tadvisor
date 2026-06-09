"""Sync git-tracked prompts to Langfuse."""

from __future__ import annotations

import argparse
import json
import logging
import sys

logger = logging.getLogger(__name__)


def cmd_prompts_sync(args: argparse.Namespace) -> int:
    from agents.prompt_loader import (
        _agent_config,
        langfuse_chat_payload,
        list_manifest_agents,
        load_agent_prompt_from_files,
        production_version_for_agent,
    )
    from config.langfuse_prompts import sync_prompt_to_langfuse
    from config.settings import get_settings

    settings = get_settings()
    label = args.label or settings.prompt_langfuse_label

    agents = [args.agent] if args.agent else list_manifest_agents()
    results: list[dict[str, object]] = []

    for agent in agents:
        cfg = _agent_config(agent)
        versions_cfg = cfg.get("versions") or {}
        prod = production_version_for_agent(agent)
        target_versions = [args.version] if args.version else list(versions_cfg.keys())

        for ver in target_versions:
            if ver not in versions_cfg:
                logger.error("Unknown version %s for agent %s", ver, agent)
                return 1
            ps = load_agent_prompt_from_files(agent, ver)
            labels = [label] if ver == prod else []
            lf_ver = sync_prompt_to_langfuse(
                name=ps.langfuse_name,
                messages=langfuse_chat_payload(ps),
                version_tag=ver,
                agent=agent,
                labels=labels,
                commit_message=f"sync {agent} {ver} from prompts/",
            )
            results.append(
                {
                    "agent": agent,
                    "version": ver,
                    "langfuse_name": ps.langfuse_name,
                    "langfuse_version": lf_ver,
                    "labels": labels,
                }
            )

    print(json.dumps({"synced": results}, indent=2))
    return 0


def register(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("prompts", help="Prompt utilities (git → Langfuse)")
    p_sub = p.add_subparsers(dest="prompts_cmd", required=True)

    sync = p_sub.add_parser("sync", help="Push prompts/manifest.yaml files to Langfuse")
    sync.add_argument("--agent", help="Single agent (default: all in manifest)")
    sync.add_argument("--version", help="Single version (default: all versions for agent)")
    sync.add_argument(
        "--label",
        default=None,
        help="Langfuse label to apply (default: manifest langfuse_label / PROMPT_LANGFUSE_LABEL; production version always labeled)",
    )
    sync.set_defaults(func=cmd_prompts_sync)
