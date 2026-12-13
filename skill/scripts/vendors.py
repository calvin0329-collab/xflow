"""Local vendor discovery, seat configuration, argument lists and result parsing."""

import json
import os
from pathlib import Path
import re
import shutil


MODELS = Path(__file__).with_name("models.json")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
ROLES = {
    "codex": ("sol", "astra"),
    "claude": ("architect", "reviewer", "fixer"),
    "gemini": ("neon", "carbon", "reviewer"),
}
SEATS = {f"{family}:{role}" for family, roles in ROLES.items() for role in roles}
MODEL_ID = re.compile(r"[\w][\w.:/-]*")


def override_path():
    home = Path.home().resolve()
    path = home / ".xflow" / "models.json"
    if path.resolve() != path:
        raise ValueError("Refusing redirected user model configuration")
    return path


def validate_override(seat, value):
    if seat not in SEATS:
        raise ValueError("Unsupported seat for model override")
    if not isinstance(value, str) or not MODEL_ID.fullmatch(value):
        raise ValueError("Invalid model identifier")
    if seat.startswith("gemini:") and value.rsplit("-", 1)[-1].lower() in EFFORTS:
        raise ValueError("Use a Gemini base model ID without an effort suffix")


def overrides():
    path = override_path()
    if not path.exists():
        return {}
    if not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("Expected a regular user models.json file")
    data = json.loads(path.read_text("utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("User models.json must map seat names to model IDs")
    for seat, value in data.items():
        validate_override(seat, value)
    return data


def discover(name):
    """Find a vendor executable without running it or inspecting its credentials."""
    override = {"claude": "CLAUDE_EXE", "agy": "AGY_EXE"}.get(name)
    if override and os.environ.get(override):
        path = Path(os.environ[override]).expanduser().absolute()
        return str(path) if path.is_file() and os.access(path, os.X_OK) else None

    # Avoid Windows implicitly searching the project's working directory.
    for directory in os.get_exec_path():
        if directory:
            # Python 3.11 does not apply PATHEXT to an absolute path.
            suffixes = (".exe", ".cmd", ".bat") if os.name == "nt" else ("",)
            for suffix in suffixes:
                found = shutil.which(str(Path(directory).absolute() / (name + suffix)))
                if found:
                    return found
    if os.name != "nt":
        return None
    local = os.environ.get("LOCALAPPDATA")
    roaming = os.environ.get("APPDATA")
    if name == "agy" and local:
        path = Path(local) / "agy/bin/agy.exe"
        if path.is_file():
            return str(path)
    if name == "claude":
        roots = [Path(roaming) / "Claude/claude-code"] if roaming else []
        if local:
            roots.extend(Path(local).glob("Packages/Claude_*/LocalCache/Roaming/Claude/claude-code"))
        copies = (p for root in roots for p in root.rglob("claude.exe") if p.is_file())
        newest = max(copies, key=lambda p: p.stat().st_mtime, default=None)
        if newest:
            return str(newest)
    return None


def _config(a, settings=None):
    if a.role not in ROLES.get(a.family, ()):
        raise ValueError(f"Unsupported seat: {a.family}:{a.role}")
    settings = overrides() if settings is None else settings
    try:
        cfg = json.loads(MODELS.read_text(encoding="utf-8-sig"))[a.family][a.role]
        seat = f"{a.family}:{a.role}"
        if seat in settings:
            cfg["base" if a.family == "gemini" else "model"] = settings[seat]
        effort = a.effort or cfg["default_effort"]
        if a.family == "gemini":
            if not isinstance(cfg["efforts"], list) or effort not in cfg["efforts"]:
                raise ValueError(f"Unsupported effort for {a.role}: {effort}")
            base = cfg["base"]
            if not isinstance(base, str) or not base:
                raise ValueError("Missing Gemini model base")
            model = f"{base}-{effort}"
        else:
            model = cfg["model"]
        if a.family == "codex":
            if cfg["sandbox"] not in ("read-only", "workspace-write"):
                raise ValueError("Invalid Codex sandbox")
        elif not isinstance(cfg["write"], bool):
            raise ValueError("Expected a Boolean write policy")
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Invalid {a.family}:{a.role} entry in models.json") from exc
    model = a.model or model
    if not isinstance(model, str) or not MODEL_ID.fullmatch(model):
        raise ValueError("Invalid model identifier")
    if effort not in EFFORTS:
        raise ValueError(f"Unsupported effort: {effort}")
    if a.family == "gemini":
        suffix = model.rsplit("-", 1)[-1].lower()
        if suffix in EFFORTS and suffix != effort:
            raise ValueError("Gemini model suffix must match the requested effort")
    if effort in ("xhigh", "max") and not a.allow_xhigh:
        raise ValueError(f"{effort} needs coordinator approval and --allow-xhigh")
    return cfg, model, effort


def _codex(a, model, effort, sandbox, result):
    args = ["exec", "-m", model, "-c", f"model_reasoning_effort={effort}",
            "--sandbox", sandbox, "--cd", str(a.work_dir), "-o", str(result),
            "--color", "never"]
    for path in a.add_dir:
        if not path.is_dir():
            raise ValueError(f"Not a directory: {path}")
        args.extend(["--add-dir", str(path)])
    if a.project != a.work_dir or not any(
        (p / ".git").exists() for p in (a.work_dir, *a.work_dir.parents)
    ):
        args.append("--skip-git-repo-check")
    if not a.use_user_config:
        args.extend(["--ignore-user-config", "--disable", "plugins", "--disable", "guardian_approval"])
        if os.name == "nt":
            args.extend(["-c", "windows.sandbox=elevated"])
    if not a.allow_subagents:
        args.extend(["--disable", "multi_agent", "--disable", "multi_agent_v2"])
    return [*args, "-"]


def _claude(a, model, effort, readonly):
    tools = ["Read", "Grep", "Glob"]
    if not readonly:
        tools.extend(["Edit", "Write", "Bash"])
    allowed = tools
    if a.allowed_tools:
        if any(t.startswith("-") or (readonly and t not in allowed) for t in a.allowed_tools):
            raise ValueError("Invalid tool override for this seat")
        allowed = a.allowed_tools
    args = ["-p", "--model", model, "--effort", effort, "--output-format", "json",
            "--no-session-persistence", "--allowedTools", *allowed]
    if not a.use_user_config:
        args.extend(["--strict-mcp-config", "--disable-slash-commands",
                     "--setting-sources", "project", "--tools", *tools])
    if readonly:
        args.extend(["--disallowedTools", "Bash", "Edit", "Write", "NotebookEdit"])
    else:
        args.extend(["--permission-mode", "acceptEdits"])
    return args


def _gemini(a, model, readonly, batch):
    limit = max(a.timeout_sec - 5, 10)
    args = ["--model", model, "--output-format", "json", "--print-timeout", f"{limit}s"]
    quote = "'" if batch else '"'
    prompt = (f"Read the file {quote}{a.prompt_file}{quote} and follow its instructions exactly. "
              "Reply with your final message only.")
    if readonly:
        args.extend(["--mode", "plan"])
        prompt = ("READ-ONLY REVIEW: use file-reading tools only. Never run shell commands "
                  "or write files. Any diff you need is inside the prompt file. " + prompt)
    else:
        args.extend(["--mode", "accept-edits", "--sandbox", "--dangerously-skip-permissions"])
    if not a.prompt_file.is_relative_to(a.work_dir):
        args.extend(["--add-dir", str(a.prompt_file.parent)])
    return [*args, "-p", prompt]


def check_batch(argv):
    # Windows can invoke cmd.exe implicitly for batch launchers, even with shell=False.
    batch = os.name == "nt" and Path(argv[0]).suffix.lower() in (".cmd", ".bat")
    if batch and any(re.search(r'["%&|<>!^\r\n]', arg) for arg in argv):
        raise ValueError("Unsafe batch argument. Use a native executable or simpler paths.")


def prepare(a, result):
    cfg, model, effort = _config(a)
    if getattr(a, "action", None) in ("dispatch", "review"):
        # A CLI can expose other vendors' models. A seat label alone is insufficient.
        prefix = {"codex": "gpt-", "gemini": "gemini-", "claude": "claude-"}[a.family]
        if not model.lower().startswith(prefix):
            raise ValueError(f"Expected a {prefix} model for {a.family}. Check models list.")
    name = "agy" if a.family == "gemini" else a.family
    exe = discover(name)
    if not exe:
        raise FileNotFoundError(f"Cannot find {name}. Check PATH and executable overrides.")
    batch = os.name == "nt" and Path(exe).suffix.lower() in (".cmd", ".bat")
    readonly = a.read_only or a.role in ("reviewer", "architect", "astra")
    if a.family == "codex":
        sandbox = a.sandbox or cfg["sandbox"]
        if sandbox not in ("workspace-write", "read-only"):
            raise ValueError("Unsupported sandbox")
        readonly = readonly or sandbox == "read-only" or cfg["sandbox"] == "read-only"
        args = _codex(a, model, effort, "read-only" if readonly else sandbox, result)
    else:
        readonly = readonly or not cfg["write"]
        if a.family == "claude":
            args = _claude(a, model, effort, readonly)
        else:
            args = _gemini(a, model, readonly, batch)
    argv = [exe, *args]
    check_batch(argv)
    return argv, readonly, model, effort


def _failure(diagnostic):
    if re.search(r"\b(?:timed?\s*out|print-timeout|deadline exceeded)\b", diagnostic, re.I):
        return "timeout"
    if re.search(r"usage limit|limit reached|rate.?limit|\b(quota|429|exhausted)\b", diagnostic, re.I):
        return "USAGE_LIMIT"
    if re.search(r"not (logged|signed) in|login required|unauthenticated|authenticate|auth login|setup-token",
                 diagnostic, re.I):
        return "AUTH"
    return "error"


def _tokens(data):
    usage = data.get("usage")
    if isinstance(usage, dict):
        fields = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")
        try:
            if usage.get("total_tokens") is not None:
                return f"{int(usage['total_tokens']):,}"
            if any(field in usage for field in fields):
                return f"{sum(int(usage.get(field) or 0) for field in fields):,}"
        except (TypeError, ValueError, OverflowError):
            pass
    return "?"


def _match(pattern, text):
    match = re.search(pattern, text, re.M | re.I)
    return match[1] if match else "?"


def parse(family, returncode, stdout, stderr, result, model, effort):
    """Parse vendor evidence. Never substitute the request for an absent report."""
    status = "ok"
    if family == "codex":
        actual = _match(r"^model:[ \t]*(\S+)", stderr)
        applied = _match(r"^reasoning effort:[ \t]*(\S+)", stderr)
        tokens = _match(r"tokens used\s*\r?\n\s*([\d,]+)", stderr)
        answer = result.read_text(encoding="utf-8-sig") if result.is_file() else ""
        errors = re.findall(r"^ERROR:.*", stderr, re.M | re.I)
        if returncode or not answer.strip():
            status = _failure("\n".join(errors) if errors else stderr)
        elif actual != model or applied != effort:
            status = "MISMATCH"
        return status, actual, applied, tokens, answer

    try:
        data = json.loads(stdout.lstrip("\ufeff"))
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return _failure(stderr + "\n" + stdout), "n/a", "n/a", "?", ""
    actual = data.get("model")
    applied = data.get("effort") or data.get("reasoning_effort")
    models = [actual] if isinstance(actual, str) and actual else []
    applied = applied if isinstance(applied, str) and applied else None
    diagnostic = "\n".join(str(data.get(key, "")) for key in ("error", "status", "message"))
    if family == "claude":
        used = data.get("modelUsage")
        if isinstance(used, dict) and used:
            models = list(used)
        answer = data.get("result")
        failed = data.get("is_error")
        if failed:
            diagnostic += "\n" + str(answer)
    else:
        answer = data.get("response")
        failed = str(data.get("status")).upper() != "SUCCESS"
        if data.get("denied_actions"):
            status = "DENIED"
    if not isinstance(answer, str):
        answer = ""
    if status == "ok":
        if returncode or failed or not answer.strip():
            status = _failure(diagnostic + "\n" + stderr)
        elif (models and model not in models) or (applied and applied != effort):
            status = "MISMATCH"
    return status, "+".join(models) or "n/a", applied or "n/a", _tokens(data), answer
