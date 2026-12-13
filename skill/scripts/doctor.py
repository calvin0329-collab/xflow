"""Offline, read-only environment and project checks. Never launch a vendor CLI."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

import project
import runner
import vendors
import workspace


def _installation(home):
    launcher = home / ".xflow/bin" / ("xflow.cmd" if os.name == "nt" else "xflow")
    if not launcher.is_file() or not os.access(launcher, os.X_OK):
        print(f"WARN Missing launcher at {launcher}. Run install.")
    else:
        found = shutil.which(launcher.name)
        if found and Path(found).resolve() == launcher.resolve():
            print(f"OK   launcher {launcher}")
        else:
            print(f"WARN Add {launcher.parent} to the front of PATH to use this launcher.")
    for name in (".claude", ".codex", ".gemini"):
        directory = home / name
        if name == ".claude" or directory.is_dir():
            skill = directory / "skills/xmodel-workflow"
            if all((skill / f).is_file() for f in ("SKILL.md", "RULES.md", "scripts/xflow.py")):
                print(f"OK   skill {skill}")
            else:
                print(f"WARN Missing or incomplete skill at {skill}. Run install.")


def _project(root):
    if not root.is_dir():
        raise ValueError(f"Project directory missing: {root}")
    agents = project.local(root, "AGENTS.md")
    body = agents.read_text("utf-8-sig") if agents.exists() else ""
    markers = project.MARKER.findall(body)
    if markers and markers != ["begin", "end"]:
        raise ValueError("Fix missing, duplicate or reversed xmodel markers in AGENTS.md.")
    usage = project.local(root, ".agents/USAGE.md")
    runs = project.local(root, ".agents/runs")
    if not markers:
        print(f"WARN No xflow block in {agents}. Run xflow init.")
        if not (usage.exists() or runs.exists()):
            return
    elif not workspace.initialized(root):
        raise ValueError("Missing .agents/TASKS.md. Run xflow init.")
    else:
        print(f"OK   Project markers in {agents}")
    if runs.exists() and not runs.is_dir():
        raise ValueError(f"Expected directory: {runs}")
    if usage.exists() and (not usage.is_file() or usage.stat().st_nlink != 1):
        raise ValueError(f"Expected a regular, unlinked file: {usage}")
    if runner.in_git(root):
        runner.check_logs(root, [usage, runs / "probe.txt"])
        print("OK   Git ignores usage and run logs")
    else:
        print("INFO Outside Git. Ignore checks do not apply.")


def run(root: Path) -> int:
    failed = sys.version_info < (3, 11)
    print("FAIL" if failed else "OK  ", "Python", sys.version.split()[0], "(requires 3.11+)")
    git = shutil.which("git")
    print(f"OK   Git {git}" if git else "WARN Git missing. Git projects require Git.")
    for name in ("codex", "claude", "agy"):
        path = vendors.discover(name)
        print(f"OK   {name} {path}" if path else f"WARN {name} missing. Its seats are unavailable.")
    _installation(Path.home())
    for family, roles in vendors.ROLES.items():
        for role in roles:
            seat = SimpleNamespace(family=family, role=role, effort=None, model=None, allow_xhigh=False)
            try:
                _, model, effort = vendors._config(seat)
                print(f"OK   {family}:{role} {model} ({effort})")
            except (OSError, ValueError) as exc:
                print(f"FAIL {family}:{role} in models.json: {exc}")
                failed = True
    try:
        _project(root.resolve())
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"FAIL Project: {exc}")
        failed = True
    return 3 if failed else 0
