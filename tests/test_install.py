"""Exercise installation with temporary homes, never the user's vendor settings."""
from contextlib import redirect_stdout
import importlib.util
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, call, patch


class InstallTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="xflow home ")
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.dest = self.home / ".claude/skills/xmodel-workflow"
        self.discover = Mock(side_effect=lambda name: "stub" if name == "claude" else None)
        source = Path(__file__).resolve().parents[1] / "skill/scripts/project.py"
        spec = importlib.util.spec_from_file_location("project", source)
        self.project = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.project)

    def install(self):
        with redirect_stdout(io.StringIO()) as output:
            self.project.install(self.home, self.discover)
        return output.getvalue()

    def test_install_twice_and_report_availability(self):
        output = self.install()
        self.assertEqual(self.discover.call_args_list, [call("codex"), call("claude"), call("agy")])
        self.assertIn("codex: MISSING", output)
        self.assertIn("claude: stub", output)
        self.assertIn("agy: MISSING", output)
        self.assertTrue((self.dest / "SKILL.md").is_file())
        for vendor in (".codex", ".gemini"):
            home = self.home / vendor
            self.assertFalse(home.exists())
            home.mkdir()
        self.install()
        self.install()
        for vendor in (".claude", ".codex", ".gemini"):
            dest = self.home / vendor / "skills/xmodel-workflow"
            self.assertTrue((dest / "scripts/models.json").is_file())
            if "copied" not in output:
                self.assertEqual(dest.resolve(), self.project.SKILL)

    def test_link_permission_failure_copies_without_losing_changes(self):
        target = "_winapi.CreateJunction" if os.name == "nt" else "pathlib.Path.symlink_to"
        with patch(target, side_effect=PermissionError("blocked"), create=True):
            self.assertIn("copied", self.install())
        self.assertNotEqual(self.dest.resolve(), self.project.SKILL)
        self.assertIn("matching copy", self.install())
        rules = self.dest / "RULES.md"
        rules.write_text("custom", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual(rules.read_text(encoding="utf-8"), "custom")

    def test_conflicting_directory_is_left_intact(self):
        self.dest.mkdir(parents=True)
        personal = self.dest / "local.txt"
        personal.write_bytes(b"keep")
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual(list(self.dest.iterdir()), [personal])
        self.assertEqual(personal.read_bytes(), b"keep")
