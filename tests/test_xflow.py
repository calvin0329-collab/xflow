import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
FAKE = Path(__file__).resolve().with_name("fake_cli.py")
BEGIN = "<!-- xmodel:begin -->"
END = "<!-- xmodel:end -->"


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="flow ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.project = self.base / "my project"
        self.project.mkdir()
        self.work = self.base / "work tree"
        self.work.mkdir()
        self.scripts = self.base / "skill/scripts"
        shutil.copytree(ROOT / "skill", self.scripts.parent)
        self.usage = self.project / ".agents/USAGE.md"
        self.capture = self.base / "capture.json"
        self.prompt = self.project / "task prompt.md"
        self.prompt.write_text("Check café ✓", encoding="utf-8")
        git = shutil.which("git")
        self.assertIsNotNone(git, "Git is required to test log privacy")
        paths = [self.base, Path(git).parent]
        if os.name == "nt":
            paths.append(Path(os.environ["SystemRoot"]) / "System32")
        self.env = {k: v for k, v in os.environ.items()
                    if k.upper() in {"SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP"}}
        self.env.update(PATH=os.pathsep.join(map(str, paths)), HOME=str(self.base),
                        USERPROFILE=str(self.base), PYTHONUTF8="1",
                        FAKE_CAPTURE=str(self.capture), GIT_CONFIG_NOSYSTEM="1")
        for name in ["codex", "claude", "agy"]:
            executable = self.base / name
            if os.name == "nt":
                executable = executable.with_suffix(".cmd")
                script = f'@echo off\n@"{sys.executable}" "{FAKE}" {name} %*\n'
            else:
                script = f'#!/bin/sh\nexec {shlex.join([sys.executable, str(FAKE), name])} "$@"\n'
            executable.write_text(script, encoding="utf-8")
            executable.chmod(0o755)
            if name != "codex":
                self.env[name.upper() + "_EXE"] = str(executable)

    def cli(self, *args, code=0, mode="ok", cwd=None):
        result = subprocess.run(
            [sys.executable, self.scripts / "xflow.py", *args],
            cwd=cwd or self.base, env=dict(self.env, FAKE_MODE=mode), timeout=15,
            capture_output=True, encoding="utf-8",
        )
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def invoke(self, family="codex", role="sol", *extra, **options):
        return self.cli("invoke-" + family, "--project", self.project, "--work-dir", self.work,
                        "--task-id", "sample", "--role", role, "--prompt-file", self.prompt.name,
                        *extra, **options)

    def row(self):
        lines = self.usage.read_text(encoding="utf-8-sig").splitlines()
        rows = [line for line in lines if line.startswith("| 20")]
        self.assertEqual(len(rows), 1, lines)
        fields = [c.strip() for c in rows[0].strip("|").split("|")]
        self.assertEqual(len(fields), 10)
        self.assertEqual(fields[1], "sample")
        self.assertTrue((self.project / fields[-1]).is_file())
        return fields

    def test_install_under_isolated_home(self):
        (self.base / ".codex").mkdir()
        for _ in range(2):
            report = self.cli("install")
            for name in ("codex", "agy", "claude"):
                self.assertIn(name + ":", report)
            for parent in (".codex", ".claude"):
                skill = self.base / parent / "skills/xmodel-workflow/SKILL.md"
                self.assertEqual(skill.read_bytes(), (ROOT / "skill/SKILL.md").read_bytes())
            self.assertFalse((self.base / ".gemini").exists())
            self.assertFalse(self.capture.exists())

    def test_shortcuts_from_nested_directory(self):
        self.cli("init", cwd=self.project)
        nested = self.project / "nested folder"
        nested.mkdir()
        self.assertIn(str(self.project), self.cli("status", cwd=nested))
        self.cli("dispatch", "codex:sol", "--task-id", "sample",
                 "--prompt-file", self.prompt.name, cwd=nested)
        self.assertEqual(self.row()[2], "codex:sol")
        self.assertIn("codex:sol", self.cli("stats", cwd=nested))
        reviews = self.project / ".agents/REVIEWS.md"
        reviews.write_text("Categories: compat, test\nCategories: test\n", encoding="utf-8")
        self.assertIn("test=2", self.cli("evolve", cwd=nested))
        (nested / ".git").mkdir()
        self.cli("dispatch", "codex:sol", "--task-id", "other",
                 "--prompt-file", self.prompt.name, cwd=nested, code=3)
        self.assertEqual(self.row()[2], "codex:sol")

    def test_review_enforces_family_role_and_readonly(self):
        self.cli("init", "--path", self.project)
        opts = ["--task-id", "sample", "--prompt-file", self.prompt.name]
        self.cli("review", "codex:astra", "--author", "codex:sol", *opts, cwd=self.project, code=3)
        self.cli("review", "claude:fixer", "--author", "codex:sol", *opts, cwd=self.project, code=3)
        self.cli("review", "gemini:reviewer", "--author", "claude:fixer", "--model",
                 "claude-sonnet-5-5-medium", *opts, cwd=self.project, code=3)
        self.assertFalse(self.capture.exists())
        self.cli("review", "claude:reviewer", "--author", "codex:sol", *opts,
                 mode="write", cwd=self.project, code=6)
        self.assertIn("READONLY_VIOLATION", self.usage.read_text(encoding="utf-8"))
        self.assertTrue((self.project / "existing.txt").exists())

    def test_foreign_task_file_does_not_enable_dispatch(self):
        (self.project / ".agents").mkdir()
        (self.project / ".agents/TASKS.md").write_bytes(b"unrelated")
        self.cli("dispatch", "codex:sol", "--task-id", "sample", "--prompt-file",
                 self.prompt.name, cwd=self.project, code=3)
        self.assertFalse(self.capture.exists())

    def test_status_no_initialization(self):
        self.assertIn("not initialized", self.cli("status", cwd=self.project))
        self.assertFalse((self.project / ".agents").exists())
        self.assertFalse(self.capture.exists())

    def test_doctor_rejects_missing_tasks(self):
        self.cli("init", "--update", cwd=self.project)
        self.assertIn("TASKS.md", self.cli("doctor", cwd=self.project, code=3))

    def test_no_shell_allowed_for_claude_review(self):
        self.invoke("claude", "reviewer")
        args = json.loads(self.capture.read_bytes())["args"]
        deny = args.index("--disallowedTools")
        self.assertFalse(any(tool.startswith("Bash") for tool in args[:deny]))
        self.assertIn("Bash", args[deny:])

    def test_external_gemini_prompt_is_isolated(self):
        (self.project / "unrelated.txt").write_bytes(b"private")
        self.invoke("gemini", "reviewer")
        data = json.loads(self.capture.read_bytes())
        args = data["args"]
        extra = Path(args[args.index("--add-dir") + 1])
        self.assertNotEqual(extra, self.project)
        self.assertEqual(data["shared"], ["prompt.md"])
        self.assertEqual(data["prompt"], self.prompt.read_text(encoding="utf-8"))
        self.assertFalse(extra.exists())

    def test_init_twice_preserves_local_files(self):
        for name in (".agents/TASKS.md", "CLAUDE.md"):
            path = self.project / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"mine")
        ignore = self.project / ".gitignore"
        ignore.write_bytes(b"local")
        for _ in range(2):
            self.cli("init-project", "--path", self.project)
        self.assertEqual((self.project / ".agents/TASKS.md").read_bytes(), b"mine")
        self.assertEqual((self.project / "CLAUDE.md").read_bytes(), b"mine")
        self.assertIn("@AGENTS.md", (self.project / "GEMINI.md").read_text(encoding="utf-8"))
        self.assertTrue((self.project / ".agents/prompts/_task.template.md").is_file())
        self.assertTrue((self.project / ".agents/runs").is_dir())
        self.assertEqual(ignore.read_text().splitlines(), ["local", ".agents/USAGE.md", ".agents/runs/"])
        self.assertEqual((self.project / "AGENTS.md").read_bytes().count(BEGIN.encode()), 1)

    def test_update_only_marked_lines(self):
        agents = self.project / "AGENTS.md"
        for nl in ("\r\n", "\n"):
            with self.subTest(nl=nl):
                prefix = f"café {BEGIN} inline  {nl}"
                suffix = f"{nl}outside  "
                agents.write_bytes(f"{prefix}{BEGIN}{nl}old{nl}{END}{suffix}".encode())
                self.cli("init-project", "--path", self.project, "--update")
                raw = agents.read_bytes().decode()
                self.assertTrue(raw.startswith(prefix + BEGIN + nl))
                self.assertTrue(raw.endswith(END + suffix))
                self.assertNotIn(nl + "old" + nl, raw)
                self.assertNotRegex(raw.replace(nl, ""), r"[\r\n]")
                self.assertFalse((self.project / ".agents").exists())

    def test_invalid_markers_leave_content_intact(self):
        agents = self.project / "AGENTS.md"
        original = f"{END}\nkeep\n{BEGIN}".encode()
        agents.write_bytes(original)
        self.cli("init-project", "--path", self.project, code=3)
        self.assertEqual(agents.read_bytes(), original)

    def test_git_requires_both_ignores_before_launch(self):
        subprocess.run(["git", "init", "-q"], cwd=self.project, env=self.env, check=True)
        for ignored in (".agents/runs/", ".agents/USAGE.md"):
            (self.project / ".gitignore").write_text(ignored, encoding="utf-8")
            self.invoke(code=3)
            self.assertFalse(self.capture.exists())
            self.assertFalse(self.usage.exists())
        self.cli("init-project", "--path", self.project)
        self.invoke()
        self.assertEqual(self.row()[8], "ok")

    def test_models_defaults_and_utf8_usage(self):
        config = self.scripts / "models.json"
        data = json.loads(config.read_text(encoding="utf-8-sig"))
        data["codex"]["sol"].update(model="fixture-model", default_effort="high")
        config.write_text(json.dumps(data), encoding="utf-8")
        answer = self.base / "copy result.md"
        self.invoke("codex", "sol", "--out-file", answer)
        self.assertEqual(answer.read_text(encoding="utf-8").strip(), "done ✓")
        capture = json.loads(self.capture.read_text(encoding="utf-8"))
        self.assertEqual(Path(capture["cwd"]), self.work)
        self.assertEqual(capture["prompt"], "Check café ✓")
        fields = self.row()
        self.assertEqual(fields[2:6], ["codex:sol", "fixture-model/high", "fixture-model", "high"])
        self.assertEqual(fields[6].replace(",", ""), "1234")

    def test_vendor_json_and_read_only_modes(self):
        self.invoke("claude", "reviewer")
        self.assertEqual(self.row()[6], "10")
        self.assertIn("--disallowedTools", json.loads(self.capture.read_text())["args"])
        self.prompt = self.work / "review.md"
        self.prompt.write_text("Review", encoding="utf-8")
        self.cli("invoke-gemini", "--project", self.project, "--work-dir", self.work,
                 "--task-id", "sample-review", "--role", "reviewer", "--prompt-file", self.prompt)
        self.assertIn("plan", json.loads(self.capture.read_text())["args"])
        lines = self.usage.read_text(encoding="utf-8-sig")
        self.assertEqual(lines.count("| Time |"), 1)
        self.assertRegex(lines, r"sample-review .*gemini:reviewer .* 42 .* ok")

    def test_exit_codes_and_usage_on_failure(self):
        for family, role, mode, code, status in [
            ("codex", "sol", "error", 3, "error"),
            ("codex", "sol", "model", 4, "MISMATCH"),
            ("codex", "sol", "effort", 4, "MISMATCH"),
            ("codex", "sol", "quota", 5, "USAGE_LIMIT"),
            ("claude", "fixer", "login", 7, "AUTH"),
            ("gemini", "neon", "deny", 3, "DENIED"),
        ]:
            with self.subTest(mode=mode):
                self.project = self.base / mode
                self.project.mkdir()
                shutil.copy(self.prompt, self.project)
                self.usage = self.project / ".agents/USAGE.md"
                self.invoke(family, role, mode=mode, code=code)
                self.assertTrue(self.row()[8].startswith(status))

    def test_readonly_change_left_for_user(self):
        existing = self.work / "existing.txt"
        for family, role in [("codex", "astra"), ("claude", "architect"), ("gemini", "reviewer")]:
            with self.subTest(family=family):
                existing.write_text("original", encoding="utf-8")
                shutil.copy(self.prompt, self.work)
                self.cli("invoke-" + family, "--project", self.project, "--work-dir", self.work,
                         "--task-id", "sample", "--role", role, "--prompt-file", self.work / self.prompt.name,
                         mode="write", code=6)
                self.assertEqual(existing.read_text(), "modified")
                self.assertIn("READONLY_VIOLATION", self.usage.read_text(encoding="utf-8").splitlines()[-1])

    def test_timeout_kills_descendant(self):
        self.invoke("codex", "sol", "--timeout-sec", "2", mode="hang", code=2)
        self.assertEqual(self.row()[8], "timeout")
        self.assertTrue(self.capture.with_suffix(".ready").exists())
        time.sleep(2.7)
        self.assertFalse(self.capture.with_suffix(".escaped").exists())

    @unittest.skipUnless(os.name == "nt", "Windows PowerShell compatibility")
    def test_legacy_wrappers_detect_non_git_writes(self):
        env = dict(self.env, FAKE_MODE="write")
        env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env["PATH"]
        # Prefer the runner's PowerShell host, with Windows PowerShell as fallback.
        shell = shutil.which("pwsh.exe") or (
            Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        )
        env["POWERSHELL_TELEMETRY_OPTOUT"] = "1"
        env["POWERSHELL_UPDATECHECK"] = "Off"
        for family, role in [("codex", "astra"), ("claude", "architect"), ("gemini", "reviewer")]:
            with self.subTest(family=family):
                target = self.work / "existing.txt"
                target.write_bytes(b"original")
                result = subprocess.run(
                    [shell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                     self.scripts / f"invoke-{family}.ps1", "-Project", self.project,
                     "-WorkDir", self.work, "-TaskId", "example", "-Role", role,
                     "-PromptFile", self.prompt, "-TimeoutSec", "10"],
                    env=env, cwd=self.work, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
                )
                self.assertEqual(target.read_bytes(), b"modified")
                self.assertEqual(result.returncode, 6, result.stdout + result.stderr)

    def test_git_index_only_change(self):
        subprocess.run(["git", "init", "-q"], cwd=self.work, env=self.env, check=True)
        (self.work / "existing.txt").write_bytes(b"unchanged")
        self.invoke("codex", "astra", mode="stage", code=6)
        self.assertEqual(self.row()[8], "READONLY_VIOLATION")

    def test_gemini_effort_mismatch_and_malformed_config(self):
        self.invoke("gemini", "neon", mode="wrong_effort", code=4)
        self.assertEqual(self.row()[5], "low")
        (self.scripts / "models.json").write_bytes(b"{}")
        self.invoke("gemini", "neon", code=3)
        self.assertEqual(self.row()[8], "MISMATCH")

    def test_no_delayed_writer_after_success(self):
        self.invoke("codex", "astra", mode="late")
        self.assertTrue(self.capture.with_suffix(".ready").exists())
        time.sleep(1.8)
        self.assertFalse((self.work / "late.txt").exists())

    def test_quoted_error_is_not_quota(self):
        self.invoke(mode="quoted")
        self.assertEqual(self.row()[8], "ok")

    def test_gemini_model_cannot_bypass_effort(self):
        self.invoke("gemini", "neon", "--model", "fixture-xhigh", code=3)
        self.invoke("gemini", "neon", "--model", "fixture-max", "--allow-xhigh", code=3)
        self.assertFalse(self.capture.exists())
        self.invoke("gemini", "neon", "--model", "fixture-xhigh", "--effort", "xhigh", "--allow-xhigh")
        self.assertEqual(self.row()[8], "ok")

    def test_reject_tracked_historical_run(self):
        def git(*args):
            subprocess.run(["git", *args], cwd=self.project, env=self.env, check=True)
        git("init", "-q")
        self.cli("init-project", "--path", self.project)
        old = self.project / ".agents/runs/old.stderr.txt"
        old.write_bytes(b"fixture")
        git("add", "-f", "--", old)
        self.invoke(code=3)
        self.assertFalse(self.capture.exists())

    @unittest.skipIf(os.name == "nt", "POSIX permissions")
    def test_private_logs_in_shared_checkout(self):
        previous = os.umask(0o022)
        try:
            self.cli("init-project", "--path", self.project)
            runs = self.usage.parent / "runs"
            self.assertEqual(runs.stat().st_mode & 0o777, 0o700)
            self.invoke()
            runs.chmod(0o755)
            self.usage.chmod(0o644)
            self.invoke()
            self.assertEqual(runs.stat().st_mode & 0o777, 0o700)
            for path in [self.usage, *runs.iterdir()]:
                self.assertEqual(path.stat().st_mode & 0o777, 0o600, path)
        finally:
            os.umask(previous)

    def test_firstpass_credits_first_executor(self):
        self.usage.parent.mkdir()
        rows = [
            ("old", "sol", "ok", "1"),
            ("one", "sol", "USAGE_LIMIT", "0"),
            ("one", "sol", "ok", "1,200"),
            ("one-review-r1", "astra", "ok", "200"),
            ("one-fix1-r2", "sol", "ok", "600"),
            ("two", "sol", "ok", "300"),
            ("two-review", "astra", "error", "?"),
        ]
        self.usage.write_text("".join(
            f"| 2025-01-0{1 if task == 'old' else 2} | {task} | codex:{role} | - | - | - | "
            f"{tokens} | 1 | {status} | - |\n" for task, role, status, tokens in rows
        ), encoding="utf-8")
        output = self.cli("firstpass", "--usage", self.usage, "--since", "2025-01-02")
        self.assertIn("codex:sol 4 2 1/2 (50%) 700 1 0", " ".join(output.split()))
        self.assertIn("codex:astra 2 0 - 200 0 1", " ".join(output.split()))
        self.assertFalse(self.capture.exists())
