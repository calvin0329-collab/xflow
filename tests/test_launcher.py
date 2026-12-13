"""Exercise user launchers from an isolated home and a separate project."""
from contextlib import redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


class LauncherTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="xflow launcher ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.bin = self.home / ".xflow/bin"
        self.command = self.bin / ("xflow.cmd" if os.name == "nt" else "xflow")
        checkout = self.home / "café & team's 100%!"
        checkout.mkdir()
        source = Path(__file__).resolve().parents[1] / "skill/scripts/launcher.py"
        copy = shutil.copyfile(source, checkout / "launcher.py")
        (checkout / "xflow.py").write_text(
            "import json, sys\nprint(json.dumps([sys.executable, *sys.argv[1:]]))\nsys.exit(7)\n",
            encoding="utf-8",
        )
        spec = importlib.util.spec_from_file_location("launcher", copy)
        self.launcher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.launcher)

    def install(self):
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.launcher.install(self.home), self.command)
        return output.getvalue()

    def test_global_invocation_forwards_arguments_and_exit_code(self):
        self.install()
        project = self.home / "unrelated project"
        project.mkdir()
        env = dict(os.environ, PATH=str(self.bin))
        found = shutil.which("xflow", path=env["PATH"])
        self.assertEqual(Path(found), self.command)
        args = ["init", "--path", "café & sample"]
        result = subprocess.run(
            [found, *args], cwd=project, env=env, capture_output=True,
            timeout=10, encoding="utf-8", errors="replace",
        )
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertEqual(json.loads(result.stdout), [sys.executable, *args])

    def test_install_twice_and_report_path_only_when_needed(self):
        with patch.dict(os.environ, PATH=""):
            self.assertIn("PATH", self.install())
            self.assertEqual(os.environ["PATH"], "")
        before = self.command.stat().st_mtime_ns
        with patch.dict(os.environ, PATH=str(self.bin)):
            self.assertNotIn("PATH", self.install())
        self.assertEqual(self.command.stat().st_mtime_ns, before)

    def test_no_overwrite(self):
        self.bin.mkdir(parents=True)
        self.command.write_bytes(b"my custom command")
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual(self.command.read_bytes(), b"my custom command")

    @unittest.skipIf(os.name == "nt", "POSIX symlinks")
    def test_refuse_redirected_bin(self):
        self.bin.parent.mkdir()
        destination = self.home / "other"
        destination.mkdir()
        self.bin.symlink_to(destination, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.install()
        self.assertFalse(self.command.exists())
