"""Dispatch, timeout and evidence collection. No shell command strings."""
import hashlib
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import time
import tempfile
import shutil
from datetime import datetime

from project import local, secure_logs
from usage import record
import vendors

CODES = {"ok": 0, "timeout": 2, "error": 3, "DENIED": 3, "MISMATCH": 4,
         "USAGE_LIMIT": 5, "READONLY_VIOLATION": 6, "AUTH": 7}


def in_git(path):
    return any(os.path.lexists(p / ".git") for p in (path, *path.parents))


def check_logs(root, paths):
    if not in_git(root):
        return
    if subprocess.check_output(["git", "-C", str(root), "ls-files", "-z", "--", ".agents/runs"]):
        raise ValueError("Tracked files found in .agents/runs. Resolve before dispatch.")
    for path in paths:
        relative = path.relative_to(root).as_posix()
        check = subprocess.run(["git", "-C", str(root), "check-ignore", "-q", "--", relative])
        if check.returncode:
            raise ValueError(f"Cannot confirm Git ignores {relative}. Run init-project and check Git.")


def fingerprint(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode):
        return os.readlink(path)
    if stat.S_ISREG(info.st_mode):
        with path.open("rb") as f:
            return info.st_mode, info.st_mtime_ns, hashlib.file_digest(f, "sha256").digest()
    return info.st_mode


def snapshot(roots, excluded):
    state = {}
    for root in roots:
        if in_git(root):
            state[root] = subprocess.check_output(
                ["git", "--no-optional-locks", "-C", str(root), "ls-files", "--stage", "-z"])
        pending = [root]
        while pending:
            for path in pending.pop().iterdir():
                if path in excluded or path.name == ".git":
                    continue
                state[path] = fingerprint(path)
                # Never descend through a symbolic link or Windows junction.
                if stat.S_ISDIR(path.lstat().st_mode) and path.resolve() == path:
                    pending.append(path)
    return state


def run_child(argv, work, prompt, stdout, stderr, timeout):
    with stdout.open("xb") as out, stderr.open("xb") as err:
        if os.name == "nt":
            import windows_job
            return windows_job.run(argv, work, prompt, out, err, timeout)
        with prompt.open("rb") as inp, subprocess.Popen(
                argv, cwd=work, stdin=inp, stdout=out, stderr=err, start_new_session=True) as child:
            expired = False
            try:
                child.wait(timeout)
            except subprocess.TimeoutExpired:
                expired = True
            finally:
                # The CLI may exit while its helpers are still running.
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            return child.wait(), expired


def invoke(a):
    if not re.fullmatch(r"[A-Za-z0-9._-]+", a.task_id) or a.timeout_sec < 1:
        raise ValueError("Invalid task ID or timeout")
    root = a.project = a.project.resolve(strict=True)
    a.work_dir = (a.work_dir or root).resolve(strict=True)
    a.add_dir = [p.resolve(strict=True) for p in a.add_dir]
    a.prompt_file = (root / a.prompt_file).resolve(strict=True)
    if not root.is_dir() or not a.work_dir.is_dir() or not a.prompt_file.is_file():
        raise ValueError("Expected project and work directories and a prompt file")
    if a.family == "gemini" and not a.prompt_file.is_relative_to(a.work_dir):
        # agy grants directory access, so share a private copy of just this prompt.
        with tempfile.TemporaryDirectory(prefix="xflow-prompt-") as tmp:
            a.prompt_file = shutil.copyfile(a.prompt_file, Path(tmp).resolve() / "prompt.md")
            return _dispatch(a)
    return _dispatch(a)


def _dispatch(a):
    root = a.project
    usage = local(root, ".agents/USAGE.md")
    runs = local(root, ".agents/runs")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    base = f"{a.task_id}-{a.family}-{a.role}-{stamp}-{os.getpid()}"
    stdout = runs / (base + (".stdout.txt" if a.family == "codex" else ".stdout.json"))
    stderr = runs / (base + ".stderr.txt")
    result = runs / (base + ".result.md")
    argv, readonly, model, effort = vendors.prepare(a, result)
    paths = [usage, runs / "probe.txt", stdout, stderr, result]
    git_project = in_git(root)
    check_logs(root, paths)
    secure_logs(runs)
    roots = {a.work_dir, *a.add_dir}
    if a.family == "gemini" and not a.prompt_file.is_relative_to(a.work_dir):
        roots.add(a.prompt_file.parent)
    excluded = {stdout, stderr}
    if a.family == "codex":
        excluded.add(result)
    if readonly:
        before = snapshot(roots, excluded)
    start = time.monotonic()
    status, actual, applied, tokens, answer = "error", "?", "?", "?", ""
    try:
        prompt = Path(os.devnull) if a.family == "gemini" else a.prompt_file
        code, expired = run_child(argv, a.work_dir, prompt, stdout, stderr, a.timeout_sec)
        status, actual, applied, tokens, answer = vendors.parse(
            a.family, code, stdout.read_text("utf-8", errors="replace"),
            stderr.read_text("utf-8", errors="replace"), result, model, effort)
        if expired:
            status = "timeout"
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(exc, file=sys.stderr)
    seconds = round(time.monotonic() - start, 2)
    if readonly:
        try:
            if snapshot(roots, excluded) != before:
                status = "READONLY_VIOLATION"
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"Read-only verification failed: {exc}", file=sys.stderr)
            status = "READONLY_VIOLATION"
    # A vendor may have modified ignore rules or redirected a log path.
    try:
        if git_project and not in_git(root):
            raise ValueError("Git workspace disappeared")
        for path in paths:
            local(root, path.relative_to(root))
        check_logs(root, paths)
        secure_logs(runs)
    except (OSError, ValueError) as exc:
        print(f"Unsafe logs after run ({status}), skipping append: {exc}", file=sys.stderr)
        return 6 if status == "READONLY_VIOLATION" else 3
    try:
        if answer and a.family != "codex":
            with result.open("x", encoding="utf-8") as f:
                f.write(answer)
        if status == "ok" and a.out_file:
            if a.out_file.resolve() in paths or a.out_file.name == ".gitignore":
                raise ValueError("Output conflicts with a log file")
            a.out_file.parent.mkdir(parents=True, exist_ok=True)
            a.out_file.write_text(answer, encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        if status == "ok":
            status = "error"
    relative = (result if result.is_file() else stdout).relative_to(root).as_posix()
    requested = model if a.family == "gemini" else f"{model}/{effort}"
    label = status + (" (readonly)" if a.read_only else "")
    record(usage, a.task_id, f"{a.family}:{a.role}", requested, actual, applied,
           tokens, seconds, label, relative)
    print(f"{label} model={actual} effort={applied} tokens={tokens} seconds={seconds} file={relative}")
    if answer:
        print(answer)
    return CODES[status]
