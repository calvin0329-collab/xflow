"""Offline diagnostics in disposable project and home directories."""
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


class DoctorTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory(prefix="xflow doctor "))
        home = Path(temp).resolve()
        self.root = home / "sample project"
        self.root.mkdir()
        scripts = Path(__file__).resolve().parents[1] / "skill/scripts"
        with patch.object(sys, "path", [str(scripts), *sys.path]):
            import doctor
        self.doctor = doctor
        self.enterContext(patch.object(Path, "home", return_value=home))
        self.enterContext(patch.dict(os.environ, {
            "HOME": str(home), "USERPROFILE": str(home), "GIT_CONFIG_NOSYSTEM": "1",
        }))
        self.discover = self.enterContext(patch.object(doctor.vendors, "discover", return_value=None))

    def check(self, expected):
        with redirect_stdout(io.StringIO()) as output:
            status = self.doctor.run(self.root)
        self.assertEqual(status, expected, output.getvalue())
        return output.getvalue()

    def test_optional_tools_and_uninitialized_project_are_warnings(self):
        with patch.object(subprocess, "Popen", side_effect=AssertionError("Unexpected process")):
            output = self.check(0)
        for label in ("Python", "Git", "codex", "claude", "agy", "launcher", "skill", "xflow init"):
            self.assertIn(label, output)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_invalid_model_in_last_active_role(self):
        config = self.doctor.vendors.MODELS
        bad = self.root / "models.json"
        models = json.loads(config.read_text("utf-8-sig"))
        del models["gemini"]["reviewer"]["base"]
        bad.write_text(json.dumps(models), encoding="utf-8")
        with patch.object(self.doctor.vendors, "MODELS", bad):
            self.assertIn("gemini:reviewer", self.check(3))

    def test_invalid_markers_preserved(self):
        agents = self.root / "AGENTS.md"
        data = b"<!-- xmodel:end -->\r\n<!-- xmodel:begin -->\r\n"
        agents.write_bytes(data)
        self.assertIn("AGENTS.md", self.check(3))
        self.assertEqual(agents.read_bytes(), data)

    def test_git_ignores_and_previously_tracked_runs(self):
        def git(*args):
            subprocess.run(["git", *args], cwd=self.root, check=True)

        git("init", "-q")
        with redirect_stdout(io.StringIO()):
            self.doctor.project.init_project(self.root, False)
        self.check(0)
        ignore = self.root / ".gitignore"
        original = ignore.read_bytes()
        ignore.write_bytes(b".agents/runs/\n")
        self.assertIn("USAGE.md", self.check(3))
        ignore.write_bytes(original)
        old = self.root / ".agents/runs/old.txt"
        old.write_bytes(b"fixture")
        git("add", "-f", "--", ".agents/runs/old.txt")
        self.assertIn("Tracked files", self.check(3))
        self.assertFalse((self.root / ".agents/USAGE.md").exists())
