"""Inspect catalogs on request. Persist only explicit per-user model choices."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from types import SimpleNamespace

import runner
import vendors


def register(commands):
    parser = commands.add_parser("models", help="inspect or override seat models")
    actions = parser.add_subparsers(dest="operation", required=True)
    actions.add_parser("list", help="list effective settings offline")
    check = actions.add_parser("check", help="query installed CLIs for available models")
    check.add_argument("--family", choices=vendors.ROLES)
    update = actions.add_parser("update", allow_abbrev=False, help="preview a user override")
    update.add_argument("seat", help="family:role")
    update.add_argument("model", nargs="?", help="model ID (Gemini base without effort)")
    update.add_argument("--reset", action="store_true", help="restore the bundled model")
    update.add_argument("--apply", action="store_true", help="save to ~/.xflow/models.json")


def _current(seat, settings):
    family, role = seat.split(":")
    args = SimpleNamespace(family=family, role=role, effort=None, model=None, allow_xhigh=True)
    return vendors._config(args, settings)[1:]


def _update(args, settings):
    if args.seat not in vendors.SEATS:
        raise ValueError("Unknown seat. See models list.")
    if args.reset == (args.model is not None):
        raise ValueError("Specify either a model ID or --reset")
    before, _ = _current(args.seat, settings)
    if args.reset:
        settings.pop(args.seat, None)
    else:
        vendors.validate_override(args.seat, args.model)
        settings[args.seat] = args.model
    after, _ = _current(args.seat, settings)
    print(f"{args.seat} {before} -> {after}")
    if not args.apply:
        print("Preview only. Add --apply to save this user override.")
        return
    path = vendors.override_path()
    path.parent.mkdir(mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        pending = Path(tmp) / "models.json"
        with pending.open("x", encoding="utf-8") as stream:
            json.dump(settings, stream, indent=2, sort_keys=True)
            stream.write("\n")
        if os.name == "posix":
            pending.chmod(0o600)
        pending.replace(path)
    print("Saved user settings in ~/.xflow/models.json")


def _available(family):
    if family == "claude":
        return set(), "unverified (no confirmed catalog command)"
    name, flags = ("codex", ["debug", "models"]) if family == "codex" else ("agy", ["models"])
    exe = vendors.discover(name)
    if not exe:
        return set(), f"unverified ({name} missing)"
    argv = [exe, *flags]
    vendors.check_batch(argv)
    # Never run inside the user's project or expose raw catalog diagnostics.
    with tempfile.TemporaryDirectory(prefix="xflow-catalog-") as tmp:
        work = Path(tmp)
        out = work / "stdout"
        code, expired = runner.run_child(argv, work, Path(os.devnull), out, work / "stderr", 20)
        if expired or code:
            raise ValueError("Catalog unavailable")
        raw = out.read_text("utf-8-sig")
    if family == "codex":
        data = json.loads(raw)
        rows = data.get("models") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            raise ValueError("Unknown Codex format")
        ids = {r["slug"] for r in rows if isinstance(r, dict) and r.get("visibility") == "list"
               and isinstance(r.get("slug"), str) and vendors.MODEL_ID.fullmatch(r["slug"])}
    else:
        ids = set(re.findall(r"^(gemini-[\w.-]+)\t", raw, re.M))
    if not ids:
        raise ValueError("No recognizable catalog entries")
    return ids, None


def _newer(model, ids):
    # Compare numeric generations only within the same variant and effort.
    current = re.fullmatch(r"(gpt|gemini)-(\d+(?:\.\d+)*)(-.+)", model)
    if not current:
        return None
    pattern = re.compile(current[1] + r"-(\d+(?:\.\d+)*)" + re.escape(current[3]))
    versions = {tuple(map(int, m[1].split("."))): name
                for name in sorted(ids) if (m := pattern.fullmatch(name))}
    if versions and max(versions) > tuple(map(int, current[2].split("."))):
        return versions[max(versions)]


def run(args):
    settings = vendors.overrides()
    if args.operation == "update":
        _update(args, settings)
        return 0
    code = 0
    for family, roles in vendors.ROLES.items():
        if args.operation == "check" and args.family and family != args.family:
            continue
        if args.operation == "check":
            try:
                ids, issue = _available(family)
            except (OSError, ValueError, subprocess.SubprocessError):
                ids, issue = set(), "unverified (catalog failed or format unknown)"
                code = 3
        for role in roles:
            seat = f"{family}:{role}"
            model, effort = _current(seat, settings)
            source = "user" if seat in settings else "bundled"
            line = f"{seat} {model} effort={effort} source={source}"
            if args.operation == "check":
                line += " " + (issue or ("listed" if model in ids else "not listed"))
                if newer := _newer(model, ids):
                    line += f" newer={newer}"
            print(line)
    return code
