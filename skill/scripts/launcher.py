"""Install a per-user entry point without editing shell startup files."""
import os
from pathlib import Path
import shlex
import shutil
import sys


def path_for(home: Path) -> Path:
    return home / ".xflow" / "bin" / ("xflow.cmd" if os.name == "nt" else "xflow")


def _script():
    python = sys.executable
    entry = str(Path(__file__).resolve().with_name("xflow.py"))
    if os.name != "nt":
        return f'#!/bin/sh\nexec {shlex.join([python, entry])} "$@"\n'.encode()

    # cmd.exe expands percent signs even in quoted paths. Disable ! expansion too.
    python, entry = (s.replace("%", "%%") for s in (python, entry))
    command = f'"{python}" "{entry}" %*'
    lines = ["@echo off", "setlocal DisableDelayedExpansion", 'set "errorlevel="']
    chcp = r'"%SystemRoot%\System32\chcp.com"'
    if not command.isascii():
        lines += ['set "oldcp="',
                  f'for /f "tokens=2 delims=:" %%i in (\'{chcp}\') do set "oldcp=%%i"',
                  f"{chcp} 65001 >nul"]
    lines += [command, 'set "result=%errorlevel%"']
    if not command.isascii():
        lines.append(f"if defined oldcp {chcp} %oldcp% >nul")
    lines.append("exit /b %result%")
    return ("\r\n".join(lines) + "\r\n").encode()


def install(home: Path) -> Path:
    target = path_for(home.resolve())
    if target.resolve() != target:
        raise ValueError(f"Refusing redirected launcher path: {target}")
    target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    content = _script()
    try:
        with target.open("xb") as stream:
            stream.write(content)
    except FileExistsError:
        if not target.is_file() or target.read_bytes() != content:
            raise ValueError(f"Move the existing launcher aside before reinstalling: {target}") from None
    if os.name != "nt" and not os.access(target, os.X_OK):
        target.chmod(0o700)
    print(f"Launcher: {target}")
    active = shutil.which("xflow")
    if not active or Path(active).resolve() != target:
        print("For the current shell, prepend the launcher directory to PATH:")
        if os.name == "nt":
            print(r'$env:Path = "$HOME\.xflow\bin;$env:Path"')
        else:
            print('export PATH="$HOME/.xflow/bin:$PATH"')
    return target
