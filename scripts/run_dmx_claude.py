#!/usr/bin/env python3
"""Run the DMX-Claude runtime bundled with this skill."""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parent.parent
CONFIG_TEMPLATE = SKILL_DIR / "assets" / "dmx-claude.example.json"


def _init_config(output: str) -> int:
    destination = Path(output).expanduser().resolve()
    if destination.exists():
        raise SystemExit(f"Refusing to overwrite existing config: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(CONFIG_TEMPLATE, destination)
    print(destination)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the self-contained DMX-Claude skill runtime."
    )
    parser.add_argument("--workdir", help="DMX case directory; defaults to the current directory")
    parser.add_argument("--config", help="Explicit dmx-claude.json path")
    parser.add_argument(
        "mode",
        nargs="?",
        default="terminal",
        choices=("terminal", "ask", "status", "command", "init-config", "verify"),
    )
    parser.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args()

    if args.mode == "init-config":
        init_parser = argparse.ArgumentParser(prog=f"{parser.prog} init-config")
        init_parser.add_argument("--output", required=True)
        init_args = init_parser.parse_args(args.arguments)
        return _init_config(init_args.output)
    if args.mode == "verify":
        if args.arguments:
            parser.error("verify does not accept additional arguments")
        from verify_bundle import main as verify_main

        return verify_main()

    if args.workdir:
        workdir = Path(args.workdir).expanduser().resolve()
        if not workdir.is_dir():
            parser.error(f"work directory does not exist: {workdir}")
        os.chdir(workdir)
    if args.config:
        config = Path(args.config).expanduser().resolve()
        if not config.is_file():
            parser.error(f"config file does not exist: {config}")
        os.environ["DMX_CLAUDE_CONFIG"] = str(config)

    if args.mode == "terminal":
        if args.arguments:
            parser.error("terminal does not accept additional arguments")
        from dmx_claude.terminal import main as terminal_main

        return terminal_main()

    from dmx_claude.cli import main as cli_main

    sys.argv = [parser.prog, args.mode, *args.arguments]
    return cli_main()


if __name__ == "__main__":
    raise SystemExit(main())
