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
import workspace
import catalog
import launcher
import doctor


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def main():
    parser = Parser(prog="xflow", description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("install", help="Install the skill and user command")
    catalog.register(commands)
    for name, help_text in (
            ("doctor", "Check local setup without calling a model"),
            ("status", "Show project and task status"),
            ("stats", "Report local seat statistics"),
            ("evolve", "Summarize local usage and review categories")):
        cmd = commands.add_parser(name, help=help_text)
        cmd.add_argument("--project", type=Path)
        if name in ("stats", "evolve"):
            cmd.add_argument("--since", help="Filter usage rows by YYYY-MM-DD")
    quick = commands.add_parser("init", help="Initialize the current project")
    quick.add_argument("--path", type=Path)
    quick.add_argument("--update", action="store_true")
    init = commands.add_parser("init-project")
    init.add_argument("--path", required=True, type=Path)
    init.add_argument("--update", action="store_true")
    stats = commands.add_parser("firstpass")
    stats.add_argument("--usage", required=True, type=Path)
    stats.add_argument("--since")
    for name in ["dispatch", "review", *("invoke-" + key for key in vendors.ROLES)]:
        family = name.removeprefix("invoke-") if name.startswith("invoke-") else None
        p = commands.add_parser(name, allow_abbrev=False)
        p.set_defaults(family=family, sandbox=None, add_dir=[], allowed_tools=[],
                       use_user_config=False, allow_subagents=False)
        p.add_argument("--project", type=Path, required=bool(family))
        p.add_argument("--work-dir", type=Path)
        p.add_argument("--prompt-file", type=Path, required=True)
        p.add_argument("--out-file", type=Path)
        p.add_argument("--task-id", required=True)
        if family:
            p.add_argument("--role", type=str.lower, choices=vendors.ROLES[family], required=True)
        else:
            p.add_argument("seat", type=str.lower, metavar="family:role")
            if name == "review":
                p.add_argument("--author", type=str.lower, required=True, metavar="family:role")
        p.add_argument("--timeout-sec", type=int, default=1800)
        p.add_argument("--effort", type=str.lower)
        p.add_argument("--allow-xhigh", action="store_true")
        p.add_argument("--model")
        p.add_argument("--read-only", action="store_true")
        if family and family != "gemini":
            p.add_argument("--use-user-config", action="store_true")
        if family == "codex":
            p.add_argument("--add-dir", type=Path, action="append")
            p.add_argument("--sandbox", choices=["workspace-write", "read-only"])
            p.add_argument("--allow-subagents", action="store_true")
        if family == "claude":
            p.add_argument("--allowed-tools", nargs="+", action="extend")
    args = parser.parse_args()
    if args.action in ("init", "init-project"):
        project.init_project(workspace.locate(args.path), args.update)
    elif args.action == "install":
        project.install(Path.home(), vendors.discover)
        launcher.install(Path.home())
    elif args.action == "doctor":
        return doctor.run(workspace.locate(args.project))
    elif args.action == "models":
        return catalog.run(args)
    elif args.action in ("status", "stats", "evolve"):
        return workspace.report(args)
    elif args.action == "firstpass":
        usage.firstpass(args.usage, args.since)
    else:
        if args.action in ("dispatch", "review"):
            workspace.prepare(args)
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
