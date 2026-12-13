"""xflow command line. Use Python 3.11 or newer."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True

import project
import runner
import usage
import vendors


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def main():
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("install")
    init = commands.add_parser("init-project")
    init.add_argument("--path", required=True, type=Path)
    init.add_argument("--update", action="store_true")
    stats = commands.add_parser("firstpass")
    stats.add_argument("--usage", required=True, type=Path)
    stats.add_argument("--since")
    for family, roles in vendors.ROLES.items():
        p = commands.add_parser("invoke-" + family, allow_abbrev=False)
        p.set_defaults(family=family, sandbox=None, add_dir=[], allowed_tools=[],
                       use_user_config=False, allow_subagents=False)
        p.add_argument("--project", type=Path, required=True)
        p.add_argument("--work-dir", type=Path)
        p.add_argument("--prompt-file", type=Path, required=True)
        p.add_argument("--out-file", type=Path)
        p.add_argument("--task-id", required=True)
        p.add_argument("--role", type=str.lower, choices=roles, required=True)
        p.add_argument("--timeout-sec", type=int, default=1800)
        p.add_argument("--effort", type=str.lower)
        p.add_argument("--allow-xhigh", action="store_true")
        p.add_argument("--model")
        p.add_argument("--read-only", action="store_true")
        if family != "gemini":
            p.add_argument("--use-user-config", action="store_true")
        if family == "codex":
            p.add_argument("--add-dir", type=Path, action="append")
            p.add_argument("--sandbox", choices=["workspace-write", "read-only"])
            p.add_argument("--allow-subagents", action="store_true")
        if family == "claude":
            p.add_argument("--allowed-tools", nargs="+", action="extend")
    args = parser.parse_args()
    if args.action == "init-project":
        project.init_project(args.path, args.update)
    elif args.action == "install":
        project.install(Path.home(), vendors.discover)
    elif args.action == "firstpass":
        usage.firstpass(args.usage, args.since)
    else:
        # Cover vendor-created result files as well as our own logs.
        previous = os.umask(0o077)
        try:
            return runner.invoke(args)
        finally:
            os.umask(previous)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"xflow: {exc}", file=sys.stderr)
        sys.exit(3)
