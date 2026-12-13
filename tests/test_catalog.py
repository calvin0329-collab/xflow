"""Model commands must be offline by default and never rewrite the checkout."""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1] / "skill/scripts"


class ModelTests(unittest.TestCase):
    def setUp(self):
        with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
            import catalog
            import vendors
        self.catalog = catalog
        self.vendors = vendors
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="models "))).resolve()
        self.file = self.home / ".xflow/models.json"
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.discover = self.enterContext(patch.object(vendors, "discover", return_value=None))
        self.parser = argparse.ArgumentParser()
        catalog.register(self.parser.add_subparsers(dest="action"))

    def command(self, *args, code=0):
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.catalog.run(self.parser.parse_args(["models", *args])), code)
        return output.getvalue()

    def config(self, family="codex", role="astra", model=None, effort=None):
        args = argparse.Namespace(family=family, role=role, model=model, effort=effort, allow_xhigh=False)
        return self.vendors._config(args)[1]

    def test_preview_apply_precedence_reset(self):
        source = self.vendors.MODELS.read_bytes()
        original = self.config()
        update = ("update", "codex:astra", "gpt-99-astra")
        self.assertIn("gpt-99-astra", self.command(*update))
        self.assertFalse(self.file.exists())
        self.command(*update, "--apply")
        self.assertEqual(self.config(), "gpt-99-astra")
        self.assertIn("gpt-99-astra", self.command("list"))
        self.assertEqual(self.config(model="one-shot"), "one-shot")
        self.command("update", "claude:fixer", "other", "--apply")
        self.command("update", "codex:astra", "--reset", "--apply")
        self.assertEqual(self.config(), original)
        self.assertEqual(json.loads(self.file.read_bytes()), {"claude:fixer": "other"})
        self.assertEqual(self.vendors.MODELS.read_bytes(), source)
        self.discover.assert_not_called()

    def test_model_id_only_and_effort_gates(self):
        for seat, value in [("gemini:hydrogen", "x"), ("codex:sol", "name;bad"),
                            ("gemini:neon", "gemini-4-neon-xhigh"), ("claude:fixer", "bad id")]:
            with self.subTest(seat=seat), self.assertRaises(ValueError):
                self.command("update", seat, value, "--apply")
        self.assertFalse(self.file.exists())
        self.command("update", "gemini:neon", "gemini-7-neon", "--apply")
        self.assertEqual(self.config("gemini", "neon", effort="high"), "gemini-7-neon-high")
        with self.assertRaises(ValueError):
            self.config("gemini", "neon", effort="xhigh")

    def test_invalid_user_file_never_overwritten(self):
        self.file.parent.mkdir()
        original = b'{"codex:astra":{"sandbox":"workspace-write"}}'
        self.file.write_bytes(original)
        with self.assertRaises(ValueError):
            self.command("update", "codex:astra", "new", "--apply")
        self.assertEqual(self.file.read_bytes(), original)

    def test_check_uses_matching_visible_models(self):
        self.command("update", "codex:astra", "gpt-6.9-astra", "--apply")
        self.discover.return_value = "fake"
        models = [{"slug": f"gpt-{v}-astra", "visibility": "list"} for v in ["6.9", "6.10"]]
        models += [{"slug": "gpt-7-astra", "visibility": "hide"},
                   {"slug": "gpt-8-preview", "visibility": "list"}]

        def fake(argv, work, stdin, out, err, timeout):
            self.assertEqual(argv, ["fake", "debug", "models"])
            out.write_text(json.dumps({"models": models}), encoding="utf-8")
            return 0, False

        with patch.object(self.catalog.runner, "run_child", side_effect=fake):
            report = self.command("check", "--family", "codex")
        self.assertIn("gpt-6.10-astra", report)
        self.assertNotIn("gpt-7-astra", report)
        self.assertNotIn("gpt-8-preview", report)
        self.assertEqual(self.config(), "gpt-6.9-astra")

    def test_no_unverified_vendor_commands(self):
        report = self.command("check", "--family", "claude")
        self.assertIn("unverified", report.lower())
        self.discover.assert_not_called()

    def test_gemini_catalog_and_noisy_failure(self):
        self.discover.return_value = "fake"

        def fake(argv, work, stdin, out, err, timeout):
            self.assertEqual(argv, ["fake", "models"])
            out.write_text("Fetching...\ngemini-99-neon-medium\tCandidate\n", encoding="utf-8")
            return 0, False

        with patch.object(self.catalog.runner, "run_child", side_effect=fake):
            report = self.command("check", "--family", "gemini")
            self.assertIn("newer=gemini-99-neon-medium", report)
            self.assertNotIn("Fetching", report)
        with patch.object(self.catalog.runner, "run_child", side_effect=OSError("private")):
            report = self.command("check", "--family", "gemini", code=3)
            self.assertIn("unverified", report)
            self.assertNotIn("private", report)
