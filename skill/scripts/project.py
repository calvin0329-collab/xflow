"""Install the skill and maintain project-local files."""
import os
import re
import shutil
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
BEGIN = "<!-- xmodel:begin -->"
END = "<!-- xmodel:end -->"
MARKER = re.compile(r"^<!-- xmodel:(begin|end) -->[ \t]*(?=\r?$)", re.M)


def link_skill(dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if os.path.lexists(dest):
        if dest.resolve() == SKILL:
            return "linked"
        files = [p for p in SKILL.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
        if all((dest / p.relative_to(SKILL)).is_file() and
               (dest / p.relative_to(SKILL)).read_bytes() == p.read_bytes() for p in files):
            return "matching copy (refresh manually)"
        raise ValueError(f"Existing installation at {dest}. Move it aside before installing.")
    try:
        if os.name == "nt":
            # CPython's junction helper does not require Developer Mode or a shell.
            import _winapi
            _winapi.CreateJunction(str(SKILL), str(dest))
        else:
            dest.symlink_to(SKILL, target_is_directory=True)
        return "linked"
    except (AttributeError, ImportError, OSError, NotImplementedError) as error:
        print(f"Link unavailable ({error}). Copying instead.")
        shutil.copytree(SKILL, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        return "copied (refresh manually)"


def install(home, discover):
    for name in ("codex", "claude", "agy"):
        print(f"{name}: {discover(name) or 'MISSING'}")
    for name in (".claude", ".codex", ".gemini"):
        if name == ".claude" or (home / name).is_dir():
            dest = home / name / "skills" / "xmodel-workflow"
            print(link_skill(dest), dest)
    print(f"XMODEL_HOME={SKILL}")


def newline(text):
    return "\r\n" if "\r\n" in text else "\n"


def local(root, relative):
    path = root / relative
    if path.resolve() != path:
        raise ValueError(f"Refusing redirected project file: {path}")
    return path


def secure_logs(runs):
    runs.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == "posix":
        runs.chmod(0o700)
        usage = local(runs.parent, "USAGE.md")
        if usage.exists():
            if not usage.is_file() or usage.stat().st_nlink != 1:
                raise ValueError("Expected a regular, unlinked usage log")
            usage.chmod(0o600)


def init_project(root, update):
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    agents = local(root, "AGENTS.md")
    raw = agents.read_bytes() if agents.exists() else b"# AGENTS.md\n\n"
    text = raw.decode("utf-8-sig")
    nl = newline(text)
    rules = (SKILL / "RULES.md").read_text("utf-8-sig").rstrip()
    if "<!-- xmodel:" in rules:
        raise ValueError("Unexpected marker in RULES.md")
    block = nl.join([BEGIN, "<!-- Managed by xflow. Edit skill/RULES.md and run init-project --update. -->",
                     rules.replace("\n", nl), END])
    markers = list(MARKER.finditer(text))
    if not markers:
        text += ("" if text.endswith("\n") else nl) + block + nl
    elif [m[1] for m in markers] == ["begin", "end"]:
        text = text[:markers[0].start()] + block + text[markers[1].end():]
    else:
        raise ValueError("AGENTS.md needs exactly one ordered pair of xmodel markers")
    data = text.encode("utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8")
    if not agents.exists() or data != raw:
        agents.write_bytes(data)
    print(f"Rules ready in {agents}")
    if update:
        return
    ignore = local(root, ".gitignore")
    old = ignore.read_bytes().decode("utf-8-sig") if ignore.exists() else ""
    missing = [line for line in (".agents/USAGE.md", ".agents/runs/") if line not in old.splitlines()]
    if missing:
        nl = newline(old)
        prefix = nl if old and not old.endswith("\n") else ""
        with ignore.open("a", encoding="utf-8", newline="") as f:
            f.write(prefix + nl.join(missing) + nl)
    secure_logs(local(root, ".agents/runs"))
    templates = SKILL / "templates"
    for source in templates.rglob("*"):
        if source.is_file():
            relative = source.relative_to(templates)
            if os.path.lexists(root / relative):
                continue
            target = local(root, relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as f:
                f.write(source.read_bytes())
