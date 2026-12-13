"""Locate project-local workflow state without changing it."""
from collections import Counter
import os
from pathlib import Path

import project
import usage
import vendors


def locate(explicit=None):
    if explicit is not None:
        return explicit.resolve()
    current = Path.cwd().resolve()
    for candidate in (current, *current.parents):
        if ((candidate / ".agents/TASKS.md").is_file()
                or os.path.lexists(candidate / ".git")):
            return candidate
    return current


def initialized(root):
    agents = project.local(root, "AGENTS.md")
    return (project.local(root, ".agents/TASKS.md").is_file() and agents.is_file()
            and project.MARKER.findall(agents.read_text("utf-8-sig")) == ["begin", "end"])


def seat(value):
    family, _, role = value.partition(":")
    if role not in vendors.ROLES.get(family, ()):
        raise ValueError(f"Unknown family:role seat {value!r}")
    return family, role


def prepare(args):
    args.project = locate(args.project)
    if not initialized(args.project):
        raise ValueError(f"Run xflow init first in {args.project}")
    args.family, args.role = seat(args.seat)
    if args.action == "review":
        author, _ = seat(args.author)
        if author == args.family or args.role not in ("astra", "reviewer"):
            raise ValueError("Use astra or reviewer from a different family than the author")
        args.read_only = True


def report(args):
    root = locate(args.project)
    print(f"Project: {root}")
    ready = initialized(root)
    ledger = project.local(root, ".agents/USAGE.md")
    if args.action == "status":
        if not ready:
            print("Project not initialized. Run xflow init.")
            return
        print("Workflow initialized")
        tasks = (root / ".agents/TASKS.md").read_text("utf-8-sig")
        for line in tasks.splitlines():
            fields = [field.strip() for field in line.strip().strip("|").split("|")]
            if (line.startswith("|") and len(fields) == 10
                    and fields[0] != "ID" and not fields[0].startswith("---")):
                print(f"{fields[0]}  {fields[8]}  {fields[1]}")
        print("Usage log available" if ledger.is_file() else "No usage recorded")
        return
    if ledger.is_file():
        usage.firstpass(ledger, args.since)
    else:
        print("No usage recorded")
    if args.action == "evolve":
        reviews = project.local(root, ".agents/REVIEWS.md")
        totals = Counter()
        if reviews.is_file():
            for line in reviews.read_text("utf-8-sig").splitlines():
                if line.startswith("Categories:"):
                    tags = {item.strip().lower() for item in line.split(":", 1)[1].split(",")}
                    totals.update(tags & {"boundary", "test", "compat", "infra", "spec"})
        print("Review categories (all dates):", " ".join(
            f"{tag}={count}" for tag, count in sorted(totals.items())) or "none")
        print("Review the evidence with another family and get approval before changing routing.")
